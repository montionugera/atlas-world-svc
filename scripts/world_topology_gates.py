#!/usr/bin/env python3
"""WORLD-01..WORLD-06 world topology gates (F-326). Python stdlib + PIL only.

Metrics follow content/studio/maps/world-gate-waivers.json `metric_definitions`
verbatim; a change to those definitions fails METRIC_DEFINITIONS until this file
is updated with it. Waivers are per row: a measured value above the row's
max_baseline_value fails (WAIVER_REGRESSION), a waived metric that now measures 0
fails (STALE_WAIVER). `--no-waivers` ignores the ledger and shows the raw RED.
"""

from __future__ import annotations

import argparse
import bisect
import copy
import functools
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STUDIO_DIR = Path(os.environ.get("ATLAS_STUDIO_DIR", ROOT / "content" / "studio"))  # test seam, as in continent_step0_3_pipeline

DIRS = ("E", "NE", "N", "NW", "W", "SW", "S", "SE")
GATE_IDS = ("WORLD-01", "WORLD-02", "WORLD-03", "WORLD-04", "WORLD-05", "WORLD-06")
METRIC_GATE = {
    "false_sea_edge_pct": "WORLD-01",
    "forbidden_islands_count": "WORLD-01",
    "forbidden_delta_islands_count": "WORLD-01",
    "parent_mask_iou_deficit": "WORLD-02",
    "invalid_travel_mode_count": "WORLD-03",
    "missing_bidirectional_links_count": "WORLD-03",
    "watershed_drainage_errors": "WORLD-04",
    "lineage_sha256_missing": "WORLD-05",
}
# sha256 of json.dumps(metric_definitions, sort_keys=True): the formulas this file implements.
METRIC_DEFINITIONS_SHA256 = (
    "7a88b74c4c0cd8ed4e270930cf49da1a794d3ec0003f6ddbcf6fc0d609146765"
)
# Frozen L0 inputs (F-325). Changing them is a reviewed tooling change, not a ledger edit.
TOPOLOGY_SHA256 = "f9e5209c858e5749600d3da6136615060dd750e0aa8f02b3d05ec55b5d7bd587"
# The reviewed 1:2.5 L0 (px_per_km 250; frames, bboxes, portals, anchors /2.5 at 4 dp, z /2.5 at 1 dp).
TOPOLOGY_SHA256_RESCALED_250 = "7ba1a5f850da0d6a0c6d4094b3655b4803a18921c5fcfbd6fb3970bc8c4f162d"
# Wave 6: the 1:2.5 L0 with kettle-whistle-viaduct moved to [11.52, 5.498] on the C01/C02 border (x = 11.52 km).
TOPOLOGY_SHA256_W6_RESCALED_250 = "7fe3ba57a0f1ffb6029195c70a8da655a3615cbcf6fa072c0a91424dd28a6db2"
ALLOWED_TOPOLOGY_SHA256S = frozenset({TOPOLOGY_SHA256, TOPOLOGY_SHA256_RESCALED_250, TOPOLOGY_SHA256_W6_RESCALED_250})
DEFAULT_PX_PER_KM = 100
SURFACE_MASK_SHA256 = "8a834c504db93f22844131e6405c7d057cca7fa6a6b3d46b2c834532a623923d"
# Regions whose step0-3 map must exist: deleting one would zero its metrics.
REQUIRED_STEP03 = tuple(
    f"continent-{n:02d}-{s}"
    for n, s in [
        (1, "hearthbloom-basin"),
        (2, "clockwork-steppe"),
        (3, "shattered-halo"),
        (4, "verdant"),
        (5, "frostbound"),
        (6, "embercaldera"),
        (7, "stormtide"),
        (8, "umbral"),
        (9, "astral"),
    ]
)
# Per-row caps measured on release/1.38 (F-325). A ledger row may lower a cap or be deleted, never added or raised.
BASELINE_CAPS: dict[str, float | int] = {
    "continent-01-hearthbloom-basin:WORLD-01:false_sea_edge_pct": 40.0,
    "continent-01-hearthbloom-basin:WORLD-01:forbidden_islands_count": 4,
    "continent-01-hearthbloom-basin:WORLD-05:lineage_sha256_missing": 5,
    "continent-01-hearthbloom-basin:WORLD-03:missing_bidirectional_links_count": 4,
    "continent-01-hearthbloom-basin:WORLD-02:parent_mask_iou_deficit": 0.8,
    "continent-01-hearthbloom-basin:WORLD-04:watershed_drainage_errors": 3,
    "continent-02-clockwork-steppe:WORLD-01:false_sea_edge_pct": 14.3182,
    "continent-02-clockwork-steppe:WORLD-01:forbidden_islands_count": 2,
    "continent-02-clockwork-steppe:WORLD-05:lineage_sha256_missing": 5,
    "continent-02-clockwork-steppe:WORLD-03:missing_bidirectional_links_count": 1,
    "continent-02-clockwork-steppe:WORLD-02:parent_mask_iou_deficit": 0.7557,
    "continent-03-shattered-halo:WORLD-01:false_sea_edge_pct": 100.0,
    "continent-03-shattered-halo:WORLD-01:forbidden_islands_count": 3,
    "continent-03-shattered-halo:WORLD-05:lineage_sha256_missing": 2,
    "continent-03-shattered-halo:WORLD-03:missing_bidirectional_links_count": 1,
    "continent-03-shattered-halo:WORLD-04:watershed_drainage_errors": 1,
    "continent-04-verdant:WORLD-01:false_sea_edge_pct": 25.6818,
    "continent-04-verdant:WORLD-01:forbidden_islands_count": 3,
    "continent-04-verdant:WORLD-05:lineage_sha256_missing": 5,
    "continent-04-verdant:WORLD-02:parent_mask_iou_deficit": 0.7058,
    "continent-04-verdant:WORLD-04:watershed_drainage_errors": 1,
    "continent-05-frostbound:WORLD-01:false_sea_edge_pct": 40.0,
    "continent-05-frostbound:WORLD-01:forbidden_islands_count": 4,
    "continent-05-frostbound:WORLD-03:invalid_travel_mode_count": 1,
    "continent-05-frostbound:WORLD-05:lineage_sha256_missing": 2,
    "continent-05-frostbound:WORLD-03:missing_bidirectional_links_count": 1,
    "continent-05-frostbound:WORLD-02:parent_mask_iou_deficit": 0.798,
    "continent-05-frostbound:WORLD-04:watershed_drainage_errors": 1,
    "continent-06-embercaldera:WORLD-03:invalid_travel_mode_count": 1,
    "continent-06-embercaldera:WORLD-05:lineage_sha256_missing": 2,
    "continent-06-embercaldera:WORLD-03:missing_bidirectional_links_count": 1,
    "continent-06-embercaldera:WORLD-02:parent_mask_iou_deficit": 0.4712,
    "continent-07-stormtide:WORLD-05:lineage_sha256_missing": 2,
    "continent-07-stormtide:WORLD-02:parent_mask_iou_deficit": 0.3511,
    "continent-08-umbral:WORLD-01:false_sea_edge_pct": 31.8182,
    "continent-08-umbral:WORLD-01:forbidden_islands_count": 2,
    "continent-08-umbral:WORLD-05:lineage_sha256_missing": 2,
    "continent-08-umbral:WORLD-02:parent_mask_iou_deficit": 0.8,
    "continent-08-umbral:WORLD-04:watershed_drainage_errors": 1,
    "continent-09-astral:WORLD-01:false_sea_edge_pct": 61.3636,
    "continent-09-astral:WORLD-05:lineage_sha256_missing": 2,
    "continent-09-astral:WORLD-02:parent_mask_iou_deficit": 0.7026,
    "continent-09-astral:WORLD-04:watershed_drainage_errors": 1,
    "continent-10-abyssal-underwater:WORLD-03:invalid_travel_mode_count": 1,
    "continent-11-buried-maw-underearth:WORLD-03:missing_bidirectional_links_count": 1,
}
MASK_SIZE = (1672, 941)
MASK_CLASSES = {0, 1, 2, 3}
WORLD_OVERVIEW_VIEW_ID = "world-overview"
IOU_TARGET = 0.80
MASK_EDGE_BAND = 0.94
MASK_EDGE_FALSE_OCEAN_MAX = 0.05
BBOX_MIN_SIDE_KM = 1.0
BBOX_ASPECT_RANGE = (0.25, 4.0)
# Geometry constants at 100 px/km; Step03.km_scale shrinks them with the map (100 / px_per_km).
COAST_KM = 0.5
SAMPLE_STEP_KM = 0.1
SAMPLE_INSET_KM = 0.05


def _topology_px_per_km(path: Path) -> int:
    try:
        st = path.stat()
    except OSError:
        return DEFAULT_PX_PER_KM
    return _read_px_per_km(str(path), st.st_mtime_ns)


@functools.lru_cache(maxsize=32)
def _read_px_per_km(path: str, _mtime_ns: int) -> int:
    return int(json.loads(Path(path).read_text(encoding="utf-8")).get("px_per_km", DEFAULT_PX_PER_KM))


def resolve_px_per_km(src: dict[str, Any] | Path | None = None) -> int:
    """L0 map resolution: a frame_km's px_per_km, else a topology dict's, else <studio>/world-topology.json
    (src dir or file, else $ATLAS_STUDIO_DIR, else the live studio), else 100."""
    if isinstance(src, dict):
        if "px_per_km" in src:
            return int(src["px_per_km"])
        if "regions" in src:
            return DEFAULT_PX_PER_KM
        src = None
    if src is None:
        src = DEFAULT_STUDIO_DIR
    path = Path(src)
    return _topology_px_per_km(path / "world-topology.json" if path.is_dir() else path)


def _v(gate_id: str, region_id: str | None, code: str, message: str) -> dict[str, Any]:
    return {
        "gate_id": gate_id,
        "region_id": region_id,
        "code": code,
        "message": message,
    }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- schema check
_ANNOTATIONS = {
    "$schema",
    "$id",
    "title",
    "description",
    "$defs",
    "default",
    "examples",
    "$comment",
}


def _type_ok(value: Any, t: str) -> bool:
    if t == "object":
        return isinstance(value, dict)
    if t == "array":
        return isinstance(value, list)
    if t == "string":
        return isinstance(value, str)
    if t == "boolean":
        return type(value) is bool
    if t == "null":
        return value is None
    if t == "integer":
        return type(value) is int
    if t == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )
    raise ValueError(f"unsupported schema type {t!r}")


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


def _same(a: Any, b: Any) -> bool:
    """Type-strict equality, nested too: true != 1 and 1 != 1.0."""
    return _canon(a) == _canon(b)


def validate_schema(
    instance: Any,
    schema: dict[str, Any],
    root: dict[str, Any] | None = None,
    path: str = "$",
) -> list[str]:
    """Strict subset of JSON Schema 2020-12. An unknown keyword raises, so nothing is silently ignored."""
    root = root if root is not None else schema
    errs: list[str] = []
    for key, sub in schema.items():
        if key in _ANNOTATIONS or key in ("then", "else"):
            continue
        if key == "$ref":
            if not sub.startswith("#/"):
                raise ValueError(f"only local $ref supported: {sub}")
            target: Any = root
            for part in sub[2:].split("/"):
                target = target[part]
            errs += validate_schema(instance, target, root, path)
        elif key == "type":
            types = sub if isinstance(sub, list) else [sub]
            if not any(_type_ok(instance, t) for t in types):
                return errs + [
                    f"{path}: expected type {sub}, got {type(instance).__name__}"
                ]
        elif key == "const":
            if not _same(instance, sub):
                errs.append(f"{path}: must equal {sub!r}, got {instance!r}")
        elif key == "enum":
            if not any(_same(instance, e) for e in sub):
                errs.append(f"{path}: {instance!r} not in enum {sub}")
        elif key == "pattern":
            if isinstance(instance, str) and not re.search(
                re.sub(r"\$$", r"\\Z", sub), instance
            ):
                errs.append(f"{path}: {instance!r} does not match {sub}")
        elif key == "minLength":
            if isinstance(instance, str) and len(instance) < sub:
                errs.append(f"{path}: shorter than {sub}")
        elif key in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
            if _type_ok(instance, "number"):
                bad = {
                    "minimum": instance < sub,
                    "maximum": instance > sub,
                    "exclusiveMinimum": instance <= sub,
                    "exclusiveMaximum": instance >= sub,
                }[key]
                if bad:
                    errs.append(f"{path}: {instance} violates {key} {sub}")
        elif key == "required":
            if isinstance(instance, dict):
                errs += [
                    f"{path}: missing required {k!r}" for k in sub if k not in instance
                ]
        elif key == "properties":
            if isinstance(instance, dict):
                for k, s in sub.items():
                    if k in instance:
                        errs += validate_schema(instance[k], s, root, f"{path}.{k}")
        elif key == "additionalProperties":
            if isinstance(instance, dict) and sub is False:
                allowed = set(schema.get("properties", {}))
                errs += [
                    f"{path}: unexpected property {k!r}"
                    for k in instance
                    if k not in allowed
                ]
            elif sub is not False:
                raise ValueError("only additionalProperties: false is supported")
        elif key == "items":
            if isinstance(instance, list):
                start = len(schema.get("prefixItems", []))
                for i, item in enumerate(instance[start:], start):
                    errs += validate_schema(item, sub, root, f"{path}[{i}]")
        elif key == "prefixItems":
            if isinstance(instance, list):
                for i, (item, s) in enumerate(zip(instance, sub)):
                    errs += validate_schema(item, s, root, f"{path}[{i}]")
        elif key == "minItems":
            if isinstance(instance, list) and len(instance) < sub:
                errs.append(f"{path}: fewer than {sub} items")
        elif key == "maxItems":
            if isinstance(instance, list) and len(instance) > sub:
                errs.append(f"{path}: more than {sub} items")
        elif key == "uniqueItems":
            if (
                sub
                and isinstance(instance, list)
                and len({_canon(x) for x in instance}) != len(instance)
            ):
                errs.append(f"{path}: items are not unique")
        elif key == "allOf":
            for s in sub:
                errs += validate_schema(instance, s, root, path)
        elif key == "not":
            if not validate_schema(instance, sub, root, path):
                errs.append(f"{path}: must not match {sub}")
        elif key == "if":
            branch = (
                "then" if not validate_schema(instance, sub, root, path) else "else"
            )
            if branch in schema:
                errs += validate_schema(instance, schema[branch], root, path)
        else:
            raise ValueError(f"unsupported schema keyword {key!r} at {path}")
    return errs


def _no_constants(name: str) -> Any:
    raise ValueError(f"non-finite JSON number {name}")


def _load_json_strict(path: Path) -> Any:
    def no_dupes(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [k for k, _ in pairs]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        if dupes:
            raise ValueError(f"duplicate JSON keys {dupes}")
        return dict(pairs)

    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=no_dupes,
        parse_constant=_no_constants,
    )


# ---------------------------------------------------------------- geometry
def _ring(poly: list[list[float]]) -> list[tuple[float, float]]:
    pts = [(float(p[0]), float(p[1])) for p in poly]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return pts


def point_in_polygon(x: float, y: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _row_crossings(ring: list[tuple[float, float]], y: float) -> list[float]:
    out = []
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y):
            out.append((xj - xi) * (y - yi) / (yj - yi) + xi)
        j = i
    return out


def dir_bin(x: float, y: float, w: float, h: float) -> str:
    nx = 2 * x / w - 1
    ny = 1 - 2 * y / h
    a = math.degrees(math.atan2(ny, nx)) % 360
    return DIRS[math.floor((a + 22.5) / 45) % 8]


def _seg_dist(
    px: float, py: float, a: tuple[float, float], b: tuple[float, float]
) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    seg2 = dx * dx + dy * dy
    t = (
        0.0
        if seg2 == 0
        else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / seg2))
    )
    return math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))


class Step03:
    def __init__(self, doc: dict[str, Any]):
        self.doc = doc
        frame = doc["frame_km"]
        self.w = float(frame["width_km"])
        self.h = float(frame["height_km"])
        self.km_scale = DEFAULT_PX_PER_KM / resolve_px_per_km(frame)
        self.landmass = _ring(doc.get("landmass_km") or [])
        self.islands = [_ring(p) for p in doc.get("islands_km") or []]
        self.deltas = [_ring(p) for p in doc.get("delta_islands_km") or []]
        self.lakes = [
            _ring(h["polygon_km"])
            for h in doc.get("hydrology") or []
            if h.get("kind") == "lake"
        ]
        self.land_rings = [self.landmass, *self.islands, *self.deltas]

    def is_land(self, x: float, y: float) -> bool:
        return any(point_in_polygon(x, y, r) for r in self.land_rings)


# ---------------------------------------------------------------- metrics
def false_sea_edge_pct(s: Step03, edge_types: dict[str, str]) -> float:
    w, h = s.w, s.h
    step, inset = SAMPLE_STEP_KM * s.km_scale, SAMPLE_INSET_KM * s.km_scale
    nx, ny = round(w / step), round(h / step)
    samples = []
    for i in range(nx):
        x = (i + 0.5) * w / nx
        samples += [(x, inset), (x, h - inset)]
    for j in range(ny):
        y = (j + 0.5) * h / ny
        samples += [(inset, y), (w - inset, y)]
    false_sea = sum(
        1
        for x, y in samples
        if not s.is_land(x, y) and edge_types[dir_bin(x, y, w, h)] != "ocean"
    )
    return round(100 * false_sea / (2 * nx + 2 * ny), 4)


def forbidden_island_count(
    rings: list[list[tuple[float, float]]], s: Step03, edge_types: dict[str, str]
) -> int:
    count = 0
    for r in rings:
        if not r:
            continue
        cx = sum(p[0] for p in r) / len(r)
        cy = sum(p[1] for p in r) / len(r)
        if edge_types[dir_bin(cx, cy, s.w, s.h)] != "ocean":
            count += 1
    return count


def _inside_spans(xs: list[float], cols: list[float]) -> list[tuple[int, int]]:
    """Column index spans where the count of crossings strictly right of the column centre is odd."""
    ks = sorted(bisect.bisect_left(cols, xc) for xc in xs)
    spans = []
    n = len(ks)
    i = n - 1
    while i >= 1:
        spans.append((ks[i - 1], ks[i]))
        i -= 2
    if i == 0:
        spans.append((0, ks[0]))
    return spans


def parent_mask_iou(
    s: Step03,
    bbox: list[float],
    mask: bytes,
    mask_w: int,
    mask_h: int,
    frame_w: float,
    frame_h: float,
) -> float:
    x_min, y_min, x_max, y_max = (float(v) for v in bbox)
    cols_i = [i for i in range(mask_w) if x_min <= (i + 0.5) * frame_w / mask_w < x_max]
    rows_j = [j for j in range(mask_h) if y_min <= (j + 0.5) * frame_h / mask_h < y_max]
    if not cols_i or not rows_j:
        return 1.0
    lx = [
        ((i + 0.5) * frame_w / mask_w - x_min) / (x_max - x_min) * s.w for i in cols_i
    ]
    n = len(cols_i)
    i0 = cols_i[0]
    ones = int.from_bytes(b"\x01" * n, "big")
    water_table = bytes(1 if v in (0, 2) else 0 for v in range(256))
    inter = union = 0
    for j in rows_j:
        ly = ((j + 0.5) * frame_h / mask_h - y_min) / (y_max - y_min) * s.h
        land = bytearray(n)
        for r in s.land_rings:
            for a, b in _inside_spans(_row_crossings(r, ly), lx):
                land[a:b] = b"\x01" * (b - a)
        lake = bytearray(n)
        for r in s.lakes:
            for a, b in _inside_spans(_row_crossings(r, ly), lx):
                lake[a:b] = b"\x01" * (b - a)
        child = (ones ^ int.from_bytes(land, "big")) | int.from_bytes(lake, "big")
        parent = int.from_bytes(
            mask[j * mask_w + i0 : j * mask_w + i0 + n].translate(water_table), "big"
        )
        inter += (child & parent).bit_count()
        union += (child | parent).bit_count()
    return 1.0 if union == 0 else inter / union


def watershed_drainage_errors(
    s: Step03, edge_types: dict[str, str]
) -> tuple[int, list[str]]:
    hyd = s.doc.get("hydrology") or []
    confluence_from = {
        h.get("confluence_from") for h in hyd if h.get("confluence_from")
    }
    w, h = s.w, s.h

    def on_border(a: tuple[float, float], b: tuple[float, float]) -> bool:
        return (
            (a[0] == 0 and b[0] == 0)
            or (a[0] == w and b[0] == w)
            or (a[1] == 0 and b[1] == 0)
            or (a[1] == h and b[1] == h)
        )

    ring = s.landmass
    coast = [
        (ring[i - 1], ring[i])
        for i in range(len(ring))
        if not on_border(ring[i - 1], ring[i])
    ]
    details = []
    for ch in hyd:
        if (
            ch.get("kind") not in ("river", "creek")
            or ch.get("confluence_into")
            or ch.get("id") in confluence_from
        ):
            continue
        line = ch.get("centerline_smooth_km") or []
        if not line:
            continue
        mx, my = float(line[-1][0]), float(line[-1][1])
        to_sea = not point_in_polygon(mx, my, ring) or any(
            _seg_dist(mx, my, a, b) <= COAST_KM * s.km_scale for a, b in coast
        )
        d = dir_bin(mx, my, w, h)
        if to_sea and edge_types[d] != "ocean":
            details.append(f"{ch.get('id')}->{d}")
    for chk in (s.doc.get("verification") or {}).get("hydrology_checks") or []:
        if chk.get("flows_downhill") is False or chk.get("mouth_connected") is False:
            details.append(f"hydrology_check {chk.get('id')} failed")
    return len(details), details


# ---------------------------------------------------------------- context
class World:
    def __init__(self, studio_dir: Path = DEFAULT_STUDIO_DIR):
        self.studio = studio_dir
        self.root = studio_dir.parents[1]
        self.maps = studio_dir / "maps"
        self.topology_path = studio_dir / "world-topology.json"
        self.waivers_path = self.maps / "world-gate-waivers.json"
        self.violations: list[dict[str, Any]] = []
        self._sha: dict[Path, str] = {}
        self.topology = self._load(
            self.topology_path, "world-topology.schema.json", strict=True
        )
        self.ledger = self._load(self.waivers_path, "world-gate-waivers.schema.json")
        self.regions = {r["id"]: r for r in (self.topology or {}).get("regions") or []}
        self.realms = {r["id"]: r for r in (self.topology or {}).get("realms") or []}
        self.step03: dict[str, Step03] = {}
        self.step4: dict[str, dict[str, Any]] = {}
        self.continents: dict[str, dict[str, Any]] = {}
        for rid in self.regions:
            try:
                self._load_region(rid)
            except (KeyError, TypeError, ValueError, IndexError, OSError) as exc:
                self.topology = None
                self.violations.append(
                    _v(
                        "WORLD-00",
                        None,
                        "CHECK_CRASH",
                        f"{rid}: malformed map input: {type(exc).__name__}: {exc}",
                    )
                )
        self.mask: bytes | None = None
        self.mask_size = (0, 0)

    def _load_region(self, rid: str) -> None:
        p = self.step03_path(rid)
        if p.is_file():
            self.step03[rid] = Step03(_load_json_strict(p))
        elif rid in REQUIRED_STEP03:
            self.violations.append(
                _v("WORLD-01", rid, "STEP03_MISSING", f"missing {self.rel(p)}")
            )
        p4 = self.maps / "step4" / f"{rid}-step4.json"
        if p4.is_file():
            self.step4[rid] = _load_json_strict(p4)
        pc = self.studio / "continents" / f"{rid}.json"
        if pc.is_file():
            self.continents[rid] = _load_json_strict(pc)
        else:
            self.violations.append(
                _v("WORLD-03", rid, "MISSING_CONTINENT", f"missing {self.rel(pc)}")
            )

    def resolve(self, rel: str) -> Path:
        prefix = "content/studio/"
        return (
            self.studio / rel[len(prefix) :]
            if rel.startswith(prefix)
            else self.root / rel
        )

    def rel(self, path: Path) -> str:
        return "content/studio/" + path.relative_to(self.studio).as_posix()

    def step03_path(self, rid: str) -> Path:
        return self.maps / "step0-3" / f"{rid}-step0-3.json"

    def sha(self, path: Path) -> str:
        if path not in self._sha:
            self._sha[path] = sha256_file(path)
        return self._sha[path]

    def _load(self, path: Path, schema_name: str, strict: bool = False) -> Any:
        """strict: a schema-invalid document is unusable (None), so later checks never read a malformed one."""
        schema_path = self.studio / "schemas" / schema_name
        try:
            doc = _load_json_strict(path)
            schema = _load_json_strict(schema_path)
        except (OSError, ValueError) as exc:
            self.violations.append(
                _v("WORLD-00", None, "SCHEMA", f"{path.name}: {exc}")
            )
            return None
        errs = validate_schema(doc, schema)
        for err in errs:
            self.violations.append(_v("WORLD-00", None, "SCHEMA", f"{path.name} {err}"))
        if errs and (strict or not isinstance(doc, dict)):
            return None
        return doc

    def surface_overview(self) -> Path:
        views = self.realms["surface"]["overview_views"]
        return self.resolve(
            next(v["image"] for v in views if v["view_id"] == WORLD_OVERVIEW_VIEW_ID)
        )


def check_integrity(world: World) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    topo = world.topology
    if topo is None:
        return out
    for realm in topo["realms"]:
        for view in realm["overview_views"]:
            p = world.resolve(view["image"])
            if not p.is_file():
                out.append(
                    _v(
                        "WORLD-00",
                        None,
                        "SHA256_MISMATCH",
                        f"missing overview {view['image']}",
                    )
                )
                continue
            if world.sha(p) != view["sha256"]:
                out.append(
                    _v(
                        "WORLD-00",
                        None,
                        "SHA256_MISMATCH",
                        f"{view['image']} sha256 {world.sha(p)[:12]} != pinned {view['sha256'][:12]}",
                    )
                )
            with Image.open(p) as im:
                if im.size != (view["width_px"], view["height_px"]):
                    out.append(
                        _v(
                            "WORLD-00",
                            None,
                            "SHA256_MISMATCH",
                            f"{view['image']} is {im.size}",
                        )
                    )
    rm = world.realms["surface"]["reference_mask"]
    mask_path = world.resolve(rm["path"])
    src = world.resolve(rm["source_image"])
    if not mask_path.is_file():
        return out + [_v("WORLD-02", None, "MASK_INVALID", f"missing {rm['path']}")]
    if world.sha(mask_path) != rm["mask_sha256"]:
        out.append(
            _v(
                "WORLD-02",
                None,
                "SHA256_MISMATCH",
                f"{rm['path']} sha256 != reference_mask.mask_sha256",
            )
        )
    if not src.is_file() or world.sha(src) != rm["source_sha256"]:
        out.append(
            _v(
                "WORLD-02",
                None,
                "SHA256_MISMATCH",
                f"{rm['source_image']} sha256 != reference_mask.source_sha256",
            )
        )
    with Image.open(mask_path) as im:
        if im.mode != "L" or im.size != MASK_SIZE:
            return out + [
                _v(
                    "WORLD-02",
                    None,
                    "MASK_INVALID",
                    f"mask must be mode L {MASK_SIZE}, got {im.mode} {im.size}",
                )
            ]
        data = im.tobytes()
    present = {
        v for v, c in enumerate(Image.frombytes("L", MASK_SIZE, data).histogram()) if c
    }
    if not present <= MASK_CLASSES:
        out.append(
            _v(
                "WORLD-02",
                None,
                "MASK_INVALID",
                f"mask values {sorted(present - MASK_CLASSES)} outside {{0,1,2,3}}",
            )
        )
    world.mask, world.mask_size = data, MASK_SIZE
    for label, path, pinned in (
        ("world-topology.json", world.topology_path, ALLOWED_TOPOLOGY_SHA256S),
        ("surface mask", mask_path, frozenset({SURFACE_MASK_SHA256})),
    ):
        if world.sha(path) not in pinned:
            out.append(
                _v(
                    "WORLD-00",
                    None,
                    "SHA256_MISMATCH",
                    f"{label} sha256 {world.sha(path)[:12]} not in frozen L0 pins {sorted(p[:12] for p in pinned)}",
                )
            )
    for rid, r in world.regions.items():
        ocean = {d for d in DIRS if r["edge_types"][d] == "ocean"}
        if set(r["sea_edges"]) != ocean:
            out.append(
                _v(
                    "WORLD-01",
                    rid,
                    "SEA_EDGES",
                    f"sea_edges {sorted(r['sea_edges'])} != ocean edge_types {sorted(ocean)}",
                )
            )
    ledger = world.ledger
    if ledger is not None:
        base = ledger.get("baseline_inputs") or {}
        if base.get("world_topology_sha256") != world.sha(world.topology_path):
            out.append(
                _v(
                    "WORLD-00",
                    None,
                    "SHA256_MISMATCH",
                    "waiver baseline_inputs.world_topology_sha256 != world-topology.json on disk",
                )
            )
        if base.get("surface_mask_sha256") != world.sha(mask_path):
            out.append(
                _v(
                    "WORLD-00",
                    None,
                    "SHA256_MISMATCH",
                    "waiver baseline_inputs.surface_mask_sha256 != surface mask on disk",
                )
            )
        defs_sha = hashlib.sha256(
            json.dumps(ledger.get("metric_definitions"), sort_keys=True).encode()
        ).hexdigest()
        if defs_sha != METRIC_DEFINITIONS_SHA256:
            out.append(
                _v(
                    "WORLD-00",
                    None,
                    "METRIC_DEFINITIONS",
                    f"metric_definitions changed (sha256 {defs_sha}); update scripts/world_topology_gates.py to the new formulas",
                )
            )
    return out


def check_bboxes(world: World) -> list[dict[str, Any]]:
    out = []
    for rid, r in world.regions.items():
        frame = world.realms[r["realm_id"]]["world_frame_km"]
        fw, fh = frame["width_km"], frame["height_km"]
        x0, y0, x1, y1 = r["world_bbox_km"]
        bw, bh = x1 - x0, y1 - y0
        if (
            not (0 <= x0 < x1 <= fw and 0 <= y0 < y1 <= fh)
            or min(bw, bh) < BBOX_MIN_SIDE_KM
        ):
            out.append(
                _v(
                    "WORLD-02",
                    rid,
                    "BBOX_INVALID",
                    f"world_bbox_km {r['world_bbox_km']} outside frame or under {BBOX_MIN_SIDE_KM} km",
                )
            )
            continue
        if not BBOX_ASPECT_RANGE[0] <= bw / bh <= BBOX_ASPECT_RANGE[1]:
            out.append(
                _v(
                    "WORLD-02",
                    rid,
                    "BBOX_INVALID",
                    f"world_bbox_km aspect {bw / bh:.3f} outside {BBOX_ASPECT_RANGE}",
                )
            )
        if r["realm_id"] == "surface":
            sf = world.realms["surface"]["world_frame_km"]
            px = r["anchor_pin_pct"][0] / 100 * sf["width_km"]
            py = r["anchor_pin_pct"][1] / 100 * sf["height_km"]
            if not (x0 <= px <= x1 and y0 <= py <= y1):
                out.append(
                    _v(
                        "WORLD-02",
                        rid,
                        "BBOX_ANCHOR",
                        f"anchor pin ({px:.2f}, {py:.2f}) km outside world_bbox_km {r['world_bbox_km']}",
                    )
                )
    return out


# Pixel scans memoised on content hashes (mask, step0-3 map, region geometry), never on paths.
_MEMO: dict[tuple[Any, ...], Any] = {}


def _mask_sha(world: World) -> str:
    return world.sha(world.resolve(world.realms["surface"]["reference_mask"]["path"]))


def check_mask_edges(world: World) -> list[dict[str, Any]]:
    if world.mask is None:
        return []
    key = (
        "edges",
        _mask_sha(world),
        _canon(world.topology["regions"]),
        _canon(world.realms["surface"]["world_frame_km"]),
    )
    if key not in _MEMO:
        _MEMO[key] = _check_mask_edges(world)
    return copy.deepcopy(_MEMO[key])


def _check_mask_edges(world: World) -> list[dict[str, Any]]:
    """Parent-side ocean vs inland_lake check: the frozen mask may not show ocean on a non-ocean edge band."""
    out = []
    mw, mh = world.mask_size
    frame = world.realms["surface"]["world_frame_km"]
    fw, fh = frame["width_km"], frame["height_km"]
    for rid, r in world.regions.items():
        if r["realm_id"] != "surface" or r["landform_class"] == "floating_sky":
            continue
        x0, y0, x1, y1 = r["world_bbox_km"]
        total = dict.fromkeys(DIRS, 0)
        ocean = dict.fromkeys(DIRS, 0)
        cols = [
            (i, 2 * ((i + 0.5) * fw / mw - x0) / (x1 - x0) - 1)
            for i in range(mw)
            if x0 <= (i + 0.5) * fw / mw < x1
        ]
        side_cols = [(i, nx) for i, nx in cols if abs(nx) >= MASK_EDGE_BAND]
        for j in range(mh):
            cy = (j + 0.5) * fh / mh
            if not y0 <= cy < y1:
                continue
            ny = 1 - 2 * (cy - y0) / (y1 - y0)
            for i, nx in cols if abs(ny) >= MASK_EDGE_BAND else side_cols:
                d = DIRS[
                    math.floor((math.degrees(math.atan2(ny, nx)) % 360 + 22.5) / 45) % 8
                ]
                total[d] += 1
                ocean[d] += world.mask[j * mw + i] == 0
        for d in DIRS:
            if (
                r["edge_types"][d] != "ocean"
                and total[d]
                and ocean[d] / total[d] > MASK_EDGE_FALSE_OCEAN_MAX
            ):
                out.append(
                    _v(
                        "WORLD-02",
                        rid,
                        "MASK_EDGE_OCEAN",
                        f"frozen mask shows ocean on {ocean[d] / total[d]:.3f} of the {d} band, edge_type {r['edge_types'][d]!r}",
                    )
                )
    return out


def check_watershed_dag(world: World) -> list[dict[str, Any]]:
    out = []
    edges: dict[str, set[str]] = {}
    for ws in world.topology["watersheds"]:
        if not ws["inflow_z_m"] > ws["outflow_z_m"]:
            out.append(
                _v(
                    "WORLD-04",
                    ws["inflow_region"],
                    "WATERSHED_DAG",
                    f"{ws['id']}: inflow_z_m {ws['inflow_z_m']} must exceed outflow_z_m {ws['outflow_z_m']}",
                )
            )
        if ws["inflow_region"] != ws["outflow_region"]:
            edges.setdefault(ws["inflow_region"], set()).add(ws["outflow_region"])
    state: dict[str, int] = {}

    def visit(n: str) -> bool:
        state[n] = 1
        for m in sorted(edges.get(n, ())):
            if state.get(m) == 1 or (state.get(m) is None and visit(m)):
                return True
        state[n] = 2
        return False

    for n in sorted(edges):
        if state.get(n) is None and visit(n):
            out.append(
                _v("WORLD-04", n, "WATERSHED_DAG", "watershed graph has a cycle")
            )
            break
    return out


def check_lineage_stale(world: World) -> list[dict[str, Any]]:
    """WORLD-05: a lineage hash that is present must equal the parent on disk (missing ones are the metric)."""
    out = []
    overview = world.surface_overview()
    parents = {
        "world_overview_sha256": world.sha(overview),
        "topology_sha256": world.sha(world.topology_path),
        "surface_mask_sha256": world.sha(
            world.resolve(world.realms["surface"]["reference_mask"]["path"])
        ),
    }
    docs: list[tuple[str | None, str, dict[str, Any]]] = []
    for rid, s in world.step03.items():
        docs.append((rid, "step0-3", s.doc))
    for rid, d in world.step4.items():
        docs.append((rid, "step4", d))
    manifest = world.maps / "step5" / "three-continents-step5-manifest.json"
    if manifest.is_file():
        docs.append((None, "step5-manifest", _load_json_strict(manifest)))
    for rid, label, doc in docs:
        want = dict(parents)
        if rid and rid in world.step03:
            want["step0_3_sha256"] = world.sha(world.step03_path(rid))
        for key, expected in want.items():
            got = doc.get(key)
            if got is not None and got != expected:
                out.append(
                    _v(
                        "WORLD-05",
                        rid,
                        "LINEAGE_STALE",
                        f"{label} {key} {str(got)[:12]} != parent on disk {expected[:12]}",
                    )
                )
    index_path = world.maps / "index.json"
    if index_path.is_file():
        files = _load_json_strict(index_path).get("files") or {}
        for path in [
            overview,
            *[world.step03_path(r) for r in world.step03],
            *[world.maps / "step4" / f"{r}-step4.json" for r in world.step4],
        ]:
            rel = world.rel(path)
            if rel in files and files[rel] != world.sha(path):
                out.append(
                    _v(
                        "WORLD-05",
                        None,
                        "LINEAGE_STALE",
                        f"maps/index.json sha256 for {rel} != disk",
                    )
                )
    return out


def _emp() -> Any:
    """Lazy: early_map_parity imports this module, and callers may import this one as scripts.world_topology_gates."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import early_map_parity

    return early_map_parity


def check_town_locks(world: World) -> list[dict[str, Any]]:
    """WORLD-06: references resolve; locked_phase4 towns also pass bearings, 3D plan and EV-1 shoreline parity."""
    emp = _emp()

    out = []
    lakes = {
        lake for ws in world.topology["watersheds"] for lake in ws["central_lakes"]
    }
    for lock in world.topology["town_locks"]:
        rid = lock["region_id"]
        node = (
            world.studio
            / "nodes"
            / rid
            / lock["district_id"]
            / f"{lock['town_id']}.json"
        )
        district = world.studio / "districts" / rid / f"{lock['district_id']}.json"
        if not district.is_file():
            out.append(
                _v(
                    "WORLD-06",
                    rid,
                    "TOWN_LOCK",
                    f"{lock['town_id']}: district file missing {world.rel(district)}",
                )
            )
        if not node.is_file():
            out.append(
                _v(
                    "WORLD-06",
                    rid,
                    "TOWN_LOCK",
                    f"{lock['town_id']}: town node missing {world.rel(node)}",
                )
            )
        if lock["lake_id"] not in lakes:
            out.append(
                _v(
                    "WORLD-06",
                    rid,
                    "TOWN_LOCK",
                    f"{lock['town_id']}: lake_id {lock['lake_id']!r} is no watershed central lake",
                )
            )
        if lock["status"] not in emp.LOCK_STATUSES:
            out.append(
                _v(
                    "WORLD-06",
                    rid,
                    "TOWN_LOCK",
                    f"{lock['town_id']}: status {lock['status']!r} is not one of {list(emp.LOCK_STATUSES)}",
                )
            )
        elif lock["status"] == "locked_phase4":
            out += [_v("WORLD-06", rid, "TOWN_LOCK", f"{lock['town_id']}: {msg}") for msg in _locked_town_failures(world, lock)]
    return out


def _locked_town_failures(world: World, lock: dict[str, Any]) -> list[str]:
    """locked_phase4: bearings are disjoint non-empty 8-way sets, the 3D plan parses, and EV-1 holds on the Step 4 doc."""
    emp = _emp()

    out = []
    wet, dry = lock.get("water_wrap_dirs"), lock.get("dry_dirs")
    for key, dirs in (("water_wrap_dirs", wet), ("dry_dirs", dry)):
        if not isinstance(dirs, list) or not dirs or not set(dirs) <= set(emp.DIRS8):
            out.append(f"{key} {dirs!r} must be a non-empty subset of {list(emp.DIRS8)}")
    if not out and set(wet) & set(dry):
        out.append(f"water_wrap_dirs and dry_dirs share {sorted(set(wet) & set(dry))}")
    plan = None
    if not lock.get("town_3d_plan"):
        out.append("locked_phase4 needs town_3d_plan")
    else:
        try:
            plan = emp.load_town_plan(world.root / lock["town_3d_plan"])
        except ValueError as exc:
            out.append(f"town_3d_plan {lock['town_3d_plan']}: {exc}")
    doc = world.step4.get(lock["region_id"])
    if out or doc is None:
        return out
    node = next((n for n in doc.get("nodes") or [] if n.get("id") == lock["town_id"]), None)
    if node is None:
        return [f"not a node of {lock['region_id']}-step4.json"]
    return emp.check_town(doc, node, lock, plan, "EV-1", gates=False)[0]


def measure(
    world: World,
) -> tuple[dict[tuple[str, str], float | int], dict[tuple[str, str], str]]:
    """Every (region_id, metric_key) value per metric_definitions; metrics that do not apply measure 0."""
    values: dict[tuple[str, str], float | int] = {}
    notes: dict[tuple[str, str], str] = {}
    contracts = world.topology["edge_contracts"]
    frame = world.realms["surface"]["world_frame_km"]
    for rid, r in world.regions.items():
        for m in METRIC_GATE:
            values[(rid, m)] = 0
        et = r["edge_types"]
        s = world.step03.get(rid)
        if s is not None:
            values[(rid, "false_sea_edge_pct")] = false_sea_edge_pct(s, et)
            values[(rid, "forbidden_islands_count")] = forbidden_island_count(
                s.islands, s, et
            )
            values[(rid, "forbidden_delta_islands_count")] = forbidden_island_count(
                s.deltas, s, et
            )
            n, details = watershed_drainage_errors(s, et)
            values[(rid, "watershed_drainage_errors")] = n
            notes[(rid, "watershed_drainage_errors")] = ", ".join(details)
            if (
                r["realm_id"] == "surface"
                and r["landform_class"] != "floating_sky"
                and world.mask is not None
            ):
                key = (
                    "iou",
                    _mask_sha(world),
                    world.sha(world.step03_path(rid)),
                    _canon(r["world_bbox_km"]),
                    _canon(frame),
                )
                if key not in _MEMO:
                    _MEMO[key] = parent_mask_iou(
                        s,
                        r["world_bbox_km"],
                        world.mask,
                        *world.mask_size,
                        frame["width_km"],
                        frame["height_km"],
                    )
                iou = _MEMO[key]
                values[(rid, "parent_mask_iou_deficit")] = round(
                    max(0.0, IOU_TARGET - iou), 4
                )
                notes[(rid, "parent_mask_iou_deficit")] = f"iou={iou:.4f}"
        links = (world.continents.get(rid) or {}).get("travel_links") or []
        bad = []
        for link in links:
            tgt = link.get("target_continent_id")
            match = [c for c in contracts if {c["a"], c["b"]} == {rid, tgt}]
            if (
                not match
                or link.get("travel_mode") not in match[0]["allowed_travel_modes"]
            ):
                bad.append(f"{link.get('travel_mode')} to {tgt}")
        values[(rid, "invalid_travel_mode_count")] = len(bad)
        notes[(rid, "invalid_travel_mode_count")] = ", ".join(bad)
        own_targets = {link.get("target_continent_id") for link in links}
        inbound = sorted(
            sid
            for sid, cdoc in world.continents.items()
            if sid != rid
            and any(
                link.get("target_continent_id") == rid
                for link in cdoc.get("travel_links") or []
            )
            and sid not in own_targets
        )
        values[(rid, "missing_bidirectional_links_count")] = len(inbound)
        notes[(rid, "missing_bidirectional_links_count")] = ", ".join(inbound)
        missing = 0
        if s is not None:
            missing += sum(
                1
                for k in ("world_overview_sha256", "topology_sha256")
                if not _is_sha(s.doc.get(k))
            )
        if rid in world.step4:
            missing += sum(
                1
                for k in ("world_overview_sha256", "topology_sha256", "step0_3_sha256")
                if not _is_sha(world.step4[rid].get(k))
            )
        values[(rid, "lineage_sha256_missing")] = missing
    return values, notes


def _is_sha(v: Any) -> bool:
    return isinstance(v, str) and len(v) == 64


def check_layout_bearings(
    world: World, placements: dict[str, tuple[float, float]]
) -> list[dict[str, Any]]:
    """WORLD-03 seams: plate centres (x east, y south) must sit on each edge contract's 8-direction bearing."""
    out = []
    for c in world.topology["edge_contracts"]:
        a, b = c["a"], c["b"]
        if a in placements and b in placements:
            (ax, ay), (bx, by) = placements[a], placements[b]
            got = DIRS[
                math.floor(
                    (math.degrees(math.atan2(ay - by, bx - ax)) % 360 + 22.5) / 45
                )
                % 8
            ]
            if got != c["dir_8_a_to_b"]:
                out.append(
                    _v(
                        "WORLD-03",
                        a,
                        "SEAM_BEARING",
                        f"layout puts {b} {got} of {a}; world-topology says {c['dir_8_a_to_b']}",
                    )
                )
    return out


def strip_layout(cids: list[str]) -> dict[str, tuple[float, float]]:
    return {cid: (float(i), 0.0) for i, cid in enumerate(cids)}


# ---------------------------------------------------------------- waivers
def apply_waivers(
    world: World,
    values: dict[tuple[str, str], float | int],
    notes: dict[tuple[str, str], str],
    no_waivers: bool,
) -> list[dict[str, Any]]:
    out = []
    waived: set[tuple[str, str]] = set()
    if not no_waivers and world.ledger is not None:
        seen: set[tuple[str, str, str]] = set()
        for row in world.ledger.get("waivers") or []:
            if not isinstance(row, dict):
                out.append(
                    _v(
                        "WORLD-00",
                        None,
                        "WAIVER_INVALID",
                        f"waiver row is not an object: {row!r}",
                    )
                )
                continue
            rid, gid, mk = (
                row.get("region_id"),
                row.get("gate_id"),
                row.get("metric_key"),
            )
            if any(
                "*" in str(row.get(k, ""))
                for k in ("row_key", "region_id", "gate_id", "metric_key")
            ):
                out.append(
                    _v(
                        str(gid),
                        rid,
                        "WAIVER_INVALID",
                        f"wildcard in waiver row {row.get('row_key')!r}",
                    )
                )
                continue
            if (
                rid not in world.regions
                or mk not in METRIC_GATE
                or gid != METRIC_GATE.get(mk)
            ):
                out.append(
                    _v(
                        str(gid),
                        rid,
                        "WAIVER_INVALID",
                        f"unknown region/gate/metric in waiver row {row.get('row_key')!r}",
                    )
                )
                continue
            if row.get("row_key") != f"{rid}:{gid}:{mk}":
                out.append(
                    _v(
                        gid,
                        rid,
                        "WAIVER_INVALID",
                        f"row_key {row.get('row_key')!r} != region_id:gate_id:metric_key",
                    )
                )
                continue
            if (rid, gid, mk) in seen:
                out.append(
                    _v(
                        gid,
                        rid,
                        "WAIVER_INVALID",
                        f"duplicate waiver row {row['row_key']}",
                    )
                )
                continue
            seen.add((rid, gid, mk))
            value, cap = values[(rid, mk)], row.get("max_baseline_value")
            pinned = BASELINE_CAPS.get(row["row_key"])
            if not _type_ok(cap, "number"):
                out.append(
                    _v(
                        gid,
                        rid,
                        "WAIVER_INVALID",
                        f"{row['row_key']}: max_baseline_value must be a number",
                    )
                )
            elif pinned is None:
                out.append(
                    _v(
                        gid,
                        rid,
                        "WAIVER_INVALID",
                        f"{row['row_key']}: not a pinned F-325 baseline row; new waivers are not allowed",
                    )
                )
            elif cap > pinned:
                out.append(
                    _v(
                        gid,
                        rid,
                        "WAIVER_INVALID",
                        f"{row['row_key']}: max_baseline_value {cap} raises the pinned baseline {pinned}",
                    )
                )
            elif value == 0:
                out.append(
                    _v(
                        gid,
                        rid,
                        "STALE_WAIVER",
                        f"{row['row_key']}: metric now measures 0; delete the waiver row",
                    )
                )
            elif value > cap:
                out.append(
                    _v(
                        gid,
                        rid,
                        "WAIVER_REGRESSION",
                        f"{row['row_key']}: {value} > max_baseline_value {cap}",
                    )
                )
            waived.add((rid, mk))
    for (rid, mk), value in sorted(values.items()):
        if value != 0 and (rid, mk) not in waived:
            note = notes.get((rid, mk))
            out.append(
                _v(
                    METRIC_GATE[mk],
                    rid,
                    mk,
                    f"{mk} = {value}" + (f" ({note})" if note else ""),
                )
            )
    return out


# ---------------------------------------------------------------- entry points
def run_gates(
    studio_dir: Path = DEFAULT_STUDIO_DIR,
    no_waivers: bool = False,
    regions: list[str] | None = None,
    gates: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """`gates` limits the report to those gate ids; schema and hash integrity (WORLD-00) always report."""
    world = World(studio_dir)
    violations = list(world.violations)
    values: dict[tuple[str, str], float | int] = {}
    if world.topology is not None:
        try:
            violations += check_integrity(world)
            violations += check_bboxes(world)
            violations += check_mask_edges(world)
            violations += check_watershed_dag(world)
            violations += check_lineage_stale(world)
            violations += check_town_locks(world)
            values, notes = measure(world)
            violations += apply_waivers(world, values, notes, no_waivers)
        except (
            KeyError,
            TypeError,
            ValueError,
            IndexError,
            ZeroDivisionError,
            OSError,
        ) as exc:
            violations.append(
                _v(
                    "WORLD-00",
                    None,
                    "CHECK_CRASH",
                    f"malformed world input: {type(exc).__name__}: {exc}",
                )
            )
    if regions:
        violations = [v for v in violations if v["region_id"] in (None, *regions)]
    if gates:
        violations = [v for v in violations if v["gate_id"] in ("WORLD-00", *gates)]
    return {
        "ok": not violations,
        "violations": violations,
        "values": {
            f"{r}:{METRIC_GATE[m]}:{m}": v for (r, m), v in sorted(values.items())
        },
        "world": world,
    }


def format_violation(v: dict[str, Any]) -> str:
    return f"[{v['gate_id']}] {v['region_id'] or 'world'} {v['code']}: {v['message']}"


def gate_errors(studio_dir: Path, gates: tuple[str, ...]) -> list[str]:
    return [
        format_violation(v) for v in run_gates(studio_dir, gates=gates)["violations"]
    ]


def inbound_link_violations(world: World, cid: str) -> list[dict[str, Any]]:
    """WORLD-03 links from other continents into `cid` whose travel_mode no edge contract allows."""
    out = []
    for sid, cdoc in sorted(world.continents.items()):
        for link in cdoc.get("travel_links") or []:
            if sid == cid or link.get("target_continent_id") != cid:
                continue
            match = [
                c
                for c in world.topology["edge_contracts"]
                if {c["a"], c["b"]} == {sid, cid}
            ]
            if (
                not match
                or link.get("travel_mode") not in match[0]["allowed_travel_modes"]
            ):
                out.append(
                    _v(
                        "WORLD-03",
                        cid,
                        "invalid_travel_mode_count",
                        f"inbound {link.get('travel_mode')} from {sid} is outside the edge contracts",
                    )
                )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="WORLD-01..06 world topology gates (fail closed)."
    )
    parser.add_argument("--studio-dir", type=Path, default=DEFAULT_STUDIO_DIR)
    parser.add_argument(
        "--no-waivers",
        action="store_true",
        help="ignore world-gate-waivers.json and report the raw defects",
    )
    parser.add_argument(
        "--region", action="append", help="only report this region (repeatable)"
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = run_gates(args.studio_dir, no_waivers=args.no_waivers, regions=args.region)
    if args.json:
        print(
            json.dumps(
                {k: report[k] for k in ("ok", "violations", "values")},
                indent=2,
                sort_keys=True,
            )
        )
    else:
        for v in report["violations"]:
            print(format_violation(v), file=sys.stderr)
        mode = "no waivers" if args.no_waivers else "per-row waivers"
        print(
            f"[{'PASS' if report['ok'] else 'FAIL'}] WORLD-01..06 ({mode}): {len(report['violations'])} violation(s)"
        )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
