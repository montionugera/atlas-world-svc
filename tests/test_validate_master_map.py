from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = REPO_ROOT / "scripts" / "master_map" / "validate_master_map.py"
SCHEMA_PATH = REPO_ROOT / "content" / "schemas" / "world-master-map.schema.json"
TOPOLOGY_PATH = REPO_ROOT / "content" / "studio" / "world-topology.json"
SIZE_CLASSES_PATH = (
    REPO_ROOT
    / "content"
    / "studio"
    / "maps"
    / "master"
    / "src"
    / "continent-01-hearthbloom-basin"
    / "size-classes.json"
)

sys.path.insert(0, str(VALIDATOR.parent))
import validate_master_map as vmm  # noqa: E402

ZERO_SHA = "0" * 64
ONE_SHA = "1" * 64
TWO_SHA = "2" * 64


def _rect_nw(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
    """Positive algebraic shoelace area in NW Y-down (+x east, +y south)."""
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _canonical_write(path: Path, obj: Any) -> Path:
    path.write_bytes(vmm.canonical_json_bytes(obj))
    return path


def make_valid_master_map(*, locked: bool = False) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Synthetic Continent 01 master map satisfying all MM-* checks and Alle L1/L2/L3."""
    # Frame: 6144 x 4914 m matching continent-01-hearthbloom-basin world_bbox_km
    # Two districts tiling the entire frame minus one chasm polygon on the east edge.
    # Chasm: x in [5644, 6144], y in [0, 4914] (width 500m)
    # District 1: x in [0, 3500], y in [0, 4914]
    # District 2: x in [3500, 5644], y in [0, 4914]
    # Town (capital): [3000..3300, 2300..2600] (300x300m, in capital band 260..360)
    # Hunting zone (starter): [3000..3200, 2600..2780] (200x180m -> across 190m, in 140..220)
    #   Shares south edge of town: [3200, 2600] -> [3000, 2600]
    # Dungeon entrance: [3800..3860, 2300..2360] (60x60m, in 30..80) in District 2
    # Landmark zone (Alle L3 null size_class): [4100..4200, 1200..1300]
    # Backdrop zone (Alle L3 valid size_class): [4300..4480, 1200..1380] (180x180m, town band)
    # Lake: [1000..2400, 2100..2900] with island [1500..1700, 2400..2600], surface_y=24.8
    # River 1 (inflow -> lake): (1700, 100) -> (1700, 2100), water_y 30.0 -> 24.8 with waterfall or gentle steps
    #   Use gentle steps <= 0.5m per step to avoid undeclared waterfall, or declare a waterfall!
    # River 2 (lake_outlet -> west frame): (1000, 2500) -> (0, 2500), water_y 24.8 -> 24.4
    # Main road from town east gate (3300, 2450) -> junction (3550, 2400) -> dungeon west gate (3800, 2330)
    #   Gentle curve so MM-RD06 passes cleanly, width 8.0m, grade < 2%

    town_fp = [
        [3000.0, 2300.0],
        [3300.0, 2300.0],
        [3300.0, 2600.0],
        [3200.0, 2600.0],
        [3000.0, 2600.0],
    ]
    clover_fp = [
        [3000.0, 2600.0],
        [3200.0, 2600.0],
        [3200.0, 2780.0],
        [3000.0, 2780.0],
    ]
    dungeon_fp = _rect_nw(3800.0, 2300.0, 3860.0, 2360.0)
    landmark_fp = _rect_nw(4100.0, 1200.0, 4200.0, 1300.0)
    backdrop_fp = _rect_nw(4300.0, 1200.0, 4480.0, 1380.0)

    lake_poly = _rect_nw(1000.0, 2100.0, 2400.0, 2900.0)
    island_poly = _rect_nw(1500.0, 2400.0, 1700.0, 2600.0)

    # River inflow: 12 steps from y=100 to y=2100, water_y drops 0.4m per step (29.2 -> 24.8)
    inflow_cl = []
    for i in range(12):
        frac = i / 11.0
        wy = round(29.2 - 4.4 * frac, 4)
        inflow_cl.append([1700.0, round(100.0 + 2000.0 * frac, 2), wy, 20.0])

    # River outflow from lake west shore to west frame edge
    outflow_cl = [
        [1000.0, 2500.0, 24.8, 30.0],
        [500.0, 2500.0, 24.6, 32.0],
        [0.0, 2500.0, 24.4, 34.0],
    ]

    # Gentle curved road from town east gate (3300, 2450) to junction (3550, 2400) to dungeon west gate (3800, 2330)
    road_a_cl = [
        [3300.0, 2450.0, 34.0],
        [3380.0, 2442.0, 34.5],
        [3465.0, 2425.0, 35.0],
        [3550.0, 2400.0, 35.5],
    ]
    road_b_cl = [
        [3550.0, 2400.0, 35.5],
        [3635.0, 2378.0, 35.2],
        [3720.0, 2354.0, 34.8],
        [3800.0, 2330.0, 34.0],
    ]

    doc: dict[str, Any] = {
        "borders": [
            {
                "id": "edge-east-rift",
                "kind": "cliff_rift",
                "neighbour_continent": "continent-02-clockwork-steppe",
                "polyline": [[6144.0, 0.0], [6144.0, 4914.0]],
            },
            {
                "id": "edge-south-chasm",
                "kind": "chasm",
                "neighbour_continent": "continent-11-abyssal",
                "polyline": [[0.0, 4914.0], [6144.0, 4914.0]],
            },
            {
                "id": "edge-west-land",
                "kind": "land_border",
                "neighbour_continent": "continent-04-verdant",
                "polyline": [[0.0, 0.0], [0.0, 4914.0]],
            },
            {
                "id": "edge-north-land",
                "kind": "land_border",
                "neighbour_continent": "continent-05-frostbound",
                "polyline": [[0.0, 0.0], [6144.0, 0.0]],
            },
        ],
        "continent_id": "continent-01-hearthbloom-basin",
        "districts": [
            {
                "biome_id": "clover-meadow",
                "id": "district-teacup-meadows",
                "level_range": [1, 15],
                "polygon": _rect_nw(0.0, 0.0, 3500.0, 4914.0),
            },
            {
                "biome_id": "stone-highlands",
                "id": "district-kilnfire-terraces",
                "level_range": [10, 20],
                "polygon": _rect_nw(3500.0, 0.0, 5644.0, 4914.0),
            },
        ],
        "frame": {
            "height_m": 4914.0,
            "origin": "NW",
            "width_m": 6144.0,
            "world_bbox_km": [5.376, 2.268, 11.52, 7.182],
        },
        "gates": [
            {
                "compass": "S",
                "heading_deg": 180.0,
                "id": "town-lantern-hollow:gate-south",
                "kind": "land",
                "pair": "hunting-area-clover-south-gate:gate-north",
                "pair_kind": "gate",
                "pos": [3100.0, 2600.0],
                "road_id": None,
                "width_m": 8.0,
                "y": 34.0,
                "zone_id": "town-lantern-hollow",
            },
            {
                "compass": "N",
                "heading_deg": 0.0,
                "id": "hunting-area-clover-south-gate:gate-north",
                "kind": "land",
                "pair": "town-lantern-hollow:gate-south",
                "pair_kind": "gate",
                "pos": [3100.0, 2600.0],
                "road_id": None,
                "width_m": 8.0,
                "y": 34.0,
                "zone_id": "hunting-area-clover-south-gate",
            },
            {
                "compass": "E",
                "heading_deg": 90.0,
                "id": "town-lantern-hollow:gate-east",
                "kind": "land",
                "pair": "dungeon-kiln-cellar:gate-west",
                "pair_kind": "gate",
                "pos": [3300.0, 2450.0],
                "road_id": "road-east-a",
                "width_m": 8.0,
                "y": 34.0,
                "zone_id": "town-lantern-hollow",
            },
            {
                "compass": "W",
                "heading_deg": 270.0,
                "id": "dungeon-kiln-cellar:gate-west",
                "kind": "land",
                "pair": "town-lantern-hollow:gate-east",
                "pair_kind": "gate",
                "pos": [3800.0, 2330.0],
                "road_id": "road-east-b",
                "width_m": 8.0,
                "y": 34.0,
                "zone_id": "dungeon-kiln-cellar",
            },
        ],
        "junctions": [
            {
                "id": "junc-east-mid",
                "pos": [3550.0, 2400.0],
                "y": 35.5,
            }
        ],
        "lakes": [
            {
                "bays": [
                    {
                        "id": "bay-east",
                        "name": "East Bay",
                        "polygon": _rect_nw(2100.0, 2300.0, 2400.0, 2700.0),
                    }
                ],
                "id": "hearthbloom-great-lake",
                "islands": [island_poly],
                "polygon": lake_poly,
                "surface_y": 24.8,
            }
        ],
        "landmarks": [
            {
                "id": "hb-golden-tree",
                "kind": "landmark",
                "origin": "template",
                "polygon": _rect_nw(4700.0, 2000.0, 4900.0, 2200.0),
                "top_y": 85.0,
            }
        ],
        "lineage": {
            "edit_ops_sha256": [ZERO_SHA],
            "seed": {
                "step0_3_sha256": ZERO_SHA,
                "step4_sha256": ONE_SHA,
                "topology_sha256": TWO_SHA,
            },
        },
        "lock": {
            "owner_signoff": None,
            "state": "draft",
            "tag": None,
        },
        "portals": [
            {
                "id": "canopy-causeway-crossing",
                "kind": "border",
                "pos": [0.0, 4140.0],
                "to_continent": "continent-04-verdant",
                "travel_mode": "overland_road",
                "y": 33.8,
            },
            {
                "id": "frostbound-glacier-pass",
                "kind": "border",
                "pos": [3472.8, 0.0],
                "to_continent": "continent-05-frostbound",
                "travel_mode": "mountain_pass",
                "y": 42.0,
            },
            {
                "id": "umbral-moor-road",
                "kind": "border",
                "pos": [0.0, 1291.2],
                "to_continent": "continent-08-umbral",
                "travel_mode": "overland_road",
                "y": 31.0,
            },
        ],
        "rivers": [
            {
                "centreline": inflow_cl,
                "id": "hearthbloom-basin-inflow",
                "kind": "river",
                "mouth": {"kind": "lake", "ref": "hearthbloom-great-lake"},
                "river_through": [],
                "source": {"kind": "frame_inflow", "ref": None},
                "waterfalls": [],
            },
            {
                "centreline": outflow_cl,
                "id": "glaze-river",
                "kind": "river",
                "mouth": {"kind": "frame_outflow", "ref": None},
                "river_through": [],
                "source": {"kind": "lake_outlet", "ref": "hearthbloom-great-lake"},
                "waterfalls": [],
            },
        ],
        "roads": [
            {
                "centreline": road_a_cl,
                "crossings": [],
                "from": "town-lantern-hollow:gate-east",
                "id": "road-east-a",
                "tier": "main",
                "to": "junc-east-mid",
                "width_m": 8.0,
            },
            {
                "centreline": road_b_cl,
                "crossings": [],
                "from": "junc-east-mid",
                "id": "road-east-b",
                "tier": "main",
                "to": "dungeon-kiln-cellar:gate-west",
                "width_m": 8.0,
            },
        ],
        "schema_version": "1.0.0-world-master-map",
        "size_classes": {
            "capital": {"max_across_m": 360, "min_across_m": 260},
            "dungeon_entrance": {"max_across_m": 80, "min_across_m": 30},
            "hunting_zone": {"max_across_m": 420, "min_across_m": 220},
            "hunting_zone_starter": {"max_across_m": 220, "min_across_m": 140},
            "town": {"max_across_m": 240, "min_across_m": 140},
        },
        "terrain": [
            {
                "id": "hearthbloom-clockwork-rift",
                "kind": "chasm",
                "polygon": _rect_nw(5644.0, 0.0, 6144.0, 4914.0),
                "y": -50.0,
            }
        ],
        "zones": [
            {
                "anchor": [3150.0, 2450.0],
                "datum": {"anchor_y": 34.6, "water_y": 24.8},
                "district_id": "district-teacup-meadows",
                "edges": [
                    {"from_index": 0, "kind": "wall", "shared_with": None, "to_index": 3},
                    {
                        "from_index": 3,
                        "kind": "shared",
                        "shared_with": "hunting-area-clover-south-gate",
                        "to_index": 4,
                    },
                    {"from_index": 4, "kind": "wall", "shared_with": None, "to_index": 0},
                ],
                "footprint": town_fp,
                "id": "town-lantern-hollow",
                "kind": "town",
                "level_range": [1, 5],
                "names": {"aliases": ["lantern-hollow", "maro-bell"], "display": "Maro Bell"},
                "origin": "authored",
                "plan": None,
                "size_class": "capital",
            },
            {
                "anchor": [3100.0, 2690.0],
                "datum": {"anchor_y": 28.4, "water_y": 24.8},
                "district_id": "district-teacup-meadows",
                "edges": [
                    {
                        "from_index": 0,
                        "kind": "shared",
                        "shared_with": "town-lantern-hollow",
                        "to_index": 1,
                    },
                    {"from_index": 1, "kind": "open", "shared_with": None, "to_index": 0},
                ],
                "footprint": clover_fp,
                "id": "hunting-area-clover-south-gate",
                "kind": "hunting_zone",
                "level_range": [1, 10],
                "names": {"aliases": ["clover-south-gate"], "display": "Clover South Gate"},
                "origin": "template",
                "plan": None,
                "size_class": "hunting_zone_starter",
            },
            {
                "anchor": [3830.0, 2330.0],
                "datum": {"anchor_y": 34.0, "water_y": 24.8},
                "district_id": "district-kilnfire-terraces",
                "edges": [
                    {"from_index": 0, "kind": "open", "shared_with": None, "to_index": 3},
                ],
                "footprint": dungeon_fp,
                "id": "dungeon-kiln-cellar",
                "kind": "dungeon_entrance",
                "level_range": [13, 15],
                "names": {"aliases": ["kiln-cellar"], "display": "Kiln Cellar"},
                "origin": "template",
                "plan": None,
                "size_class": "dungeon_entrance",
            },
            {
                "anchor": [4150.0, 1250.0],
                "datum": {"anchor_y": 40.0, "water_y": 24.8},
                "district_id": "district-kilnfire-terraces",
                "edges": [],
                "footprint": landmark_fp,
                "id": "landmark-sun-obelisk",
                "kind": "landmark",
                "level_range": [1, 20],
                "names": {"aliases": [], "display": "Sun Obelisk"},
                "origin": "template",
                "plan": None,
                "size_class": None,
            },
            {
                "anchor": [4390.0, 1290.0],
                "datum": {"anchor_y": 42.0, "water_y": 24.8},
                "district_id": "district-kilnfire-terraces",
                "edges": [],
                "footprint": backdrop_fp,
                "id": "backdrop-east-meadow",
                "kind": "backdrop",
                "level_range": [1, 20],
                "names": {"aliases": [], "display": "East Meadow"},
                "origin": "template",
                "plan": None,
                "size_class": "town",
            },
        ],
    }

    ledger: list[dict[str, Any]] = []
    if locked:
        mm_sha = vmm.compute_master_map_sha256(doc)
        signoff = {
            "inspector_build_sha256": ONE_SHA,
            "master_map_sha256": mm_sha,
            "owner_ref": "owner@atlas",
            "owner_words": "Approved Continent 01 master map",
            "screenshot_sha256s": [TWO_SHA],
            "signoff_id": "signoff-c01-001",
            "timestamp": "2026-12-14T16:18:00+07:00",
        }
        doc["lock"] = {
            "owner_signoff": signoff,
            "state": "locked",
            "tag": "contracts/v1.1.0",
        }
        ledger.append(
            {
                "continent_id": "continent-01-hearthbloom-basin",
                **signoff,
            }
        )
    return doc, ledger


def _run_cli(
    tmp_path: Path,
    doc: dict[str, Any] | None = None,
    *,
    raw_text: str | None = None,
    stage: str = "draft",
    ledger: list[dict[str, Any]] | None = None,
    topology: Path | None = None,
    size_classes: Path | None = None,
    repo_root: Path | None = None,
    missing_file: bool = False,
) -> tuple[int, dict[str, Any], str]:
    mm_path = tmp_path / "continent-01.master-map.json"
    if not missing_file:
        if raw_text is not None:
            mm_path.write_text(raw_text, encoding="utf-8")
        elif doc is not None:
            _canonical_write(mm_path, doc)

    json_out = tmp_path / "report.json"
    json_out.unlink(missing_ok=True)
    cmd = [
        sys.executable,
        str(VALIDATOR),
        "--master-map",
        str(mm_path),
        "--stage",
        stage,
        "--schema",
        str(SCHEMA_PATH),
        "--json-out",
        str(json_out),
    ]
    if ledger is not None:
        ledger_path = tmp_path / "signoffs.jsonl"
        ledger_path.write_text(
            "\n".join(json.dumps(r, sort_keys=True) for r in ledger) + "\n",
            encoding="utf-8",
        )
        cmd.extend(["--signoff-ledger", str(ledger_path)])
    if topology is not None:
        cmd.extend(["--topology", str(topology)])
    if size_classes is not None:
        cmd.extend(["--size-classes", str(size_classes)])
    if repo_root is not None:
        cmd.extend(["--repo-root", str(repo_root)])

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    report = json.loads(json_out.read_text(encoding="utf-8")) if json_out.is_file() else {}
    return proc.returncode, report, proc.stdout + proc.stderr


def _check_map(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in report.get("checks", [])}


# ---------------------------------------------------------------------------
# 1. Valid synthetic fixture: draft & lock + explicit SKIP verification (G6)
# ---------------------------------------------------------------------------

def test_valid_draft_passes_with_explicit_skips(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map(locked=False)
    rc, report, out = _run_cli(tmp_path, doc, stage="draft")
    assert rc == 0, out
    assert report["status"] == "PASS"
    cmap = _check_map(report)
    # Explicit SKIPs when optional inputs omitted (G6)
    for skip_id in ("MM-S07", "MM-S08", "MM-G07", "MM-R06", "MM-L04", "MM-L06", "MM-K03", "MM-K04"):
        assert cmap[skip_id]["status"] == "SKIP", f"{skip_id} should be SKIP, got {cmap[skip_id]}"
    assert cmap["MM-S01"]["status"] == "PASS"
    assert cmap["MM-K01"]["status"] == "PASS"
    assert cmap["MM-K02"]["status"] == "PASS"


def test_valid_lock_passes_with_signoff_ledger_and_size_classes(tmp_path: Path) -> None:
    doc, ledger = make_valid_master_map(locked=True)
    rc, report, out = _run_cli(
        tmp_path,
        doc,
        stage="lock",
        ledger=ledger,
        size_classes=SIZE_CLASSES_PATH,
    )
    assert rc == 0, out
    assert report["status"] == "PASS"
    cmap = _check_map(report)
    assert cmap["MM-K02"]["status"] == "PASS"
    assert cmap["MM-L06"]["status"] == "SKIP"


# ---------------------------------------------------------------------------
# 2. Incomplete inputs -> exit 2
# ---------------------------------------------------------------------------

def test_missing_master_map_exits_2(tmp_path: Path) -> None:
    rc, report, _ = _run_cli(tmp_path, missing_file=True)
    assert rc == 2
    assert report["status"] == "INCOMPLETE"


def test_malformed_json_exits_2(tmp_path: Path) -> None:
    rc, report, _ = _run_cli(tmp_path, raw_text="{not valid json")
    assert rc == 2
    assert report["status"] == "INCOMPLETE"


def test_nan_constant_rejected_exit_2(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map(locked=False)
    text = json.dumps(doc).replace("4914.0", "NaN", 1)
    rc, report, _ = _run_cli(tmp_path, raw_text=text)
    assert rc == 2
    assert report["status"] == "INCOMPLETE"


def test_lock_stage_without_signoff_ledger_exits_2(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map(locked=True)
    rc, report, _ = _run_cli(tmp_path, doc, stage="lock", ledger=None)
    assert rc == 2
    assert report["status"] == "INCOMPLETE"


# ---------------------------------------------------------------------------
# 3. Schema-driven negative tests (G2: all 19 Draft 2020-12 keywords)
# ---------------------------------------------------------------------------

def test_schema_rejects_extra_property(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["unexpected_key"] = 123
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-S01"]["status"] == "FAIL"


def test_schema_rejects_town_with_null_size_class(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["zones"][0]["size_class"] = None
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-S01"]["status"] == "FAIL"


def test_schema_rejects_locked_without_owner_signoff(tmp_path: Path) -> None:
    doc, ledger = make_valid_master_map(locked=True)
    doc["lock"]["owner_signoff"] = None
    rc, report, _ = _run_cli(tmp_path, doc, stage="lock", ledger=ledger)
    assert rc == 1
    assert _check_map(report)["MM-S01"]["status"] == "FAIL"


def test_schema_rejects_invalid_id_regex(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["landmarks"][0]["id"] = "INVALID UPPERCASE!"
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-S01"]["status"] == "FAIL"


def test_schema_enforces_exclusive_maximum_and_min_length(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["gates"][0]["heading_deg"] = 360.0  # exclusiveMaximum: 360
    doc["zones"][0]["names"]["display"] = ""  # minLength: 1
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    s01_errs = "\n".join(_check_map(report)["MM-S01"]["details"]["errors"])
    assert "exclusiveMaximum" in s01_errs
    assert "minLength" in s01_errs


def test_schema_rejects_bool_as_number_and_duplicate_aliases(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["zones"][0]["names"]["aliases"] = ["dup", "dup"]
    doc["junctions"][0]["y"] = True
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    s01_errs = "\n".join(_check_map(report)["MM-S01"]["details"]["errors"])
    assert "duplicate" in s01_errs
    assert "expected type" in s01_errs


# ---------------------------------------------------------------------------
# 4. Geometric & non-convex negative tests (G4, G5)
# ---------------------------------------------------------------------------

def test_inverted_winding_fails_mm_s02(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["zones"][2]["footprint"] = list(reversed(doc["zones"][2]["footprint"]))
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-S02"]["status"] == "FAIL"


def test_non_convex_l_shape_overlap_and_disjoint_nesting(tmp_path: Path) -> None:
    # Interlocking non-convex L-shapes whose convex hulls overlap, but polygons do NOT overlap -> PASS
    l_shape_a = [
        [4100.0, 1200.0],
        [4200.0, 1200.0],
        [4200.0, 1230.0],
        [4130.0, 1230.0],
        [4130.0, 1300.0],
        [4100.0, 1300.0],
    ]
    nested_box_disjoint = _rect_nw(4140.0, 1240.0, 4200.0, 1300.0)
    doc, _ = make_valid_master_map()
    doc["zones"][3]["footprint"] = l_shape_a
    doc["zones"][3]["anchor"] = [4115.0, 1215.0]
    doc["zones"][4]["footprint"] = nested_box_disjoint
    doc["zones"][4]["anchor"] = [4170.0, 1270.0]
    doc["zones"][4]["size_class"] = None
    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    assert _check_map(report)["MM-S03"]["status"] == "PASS"

    # Now nudge the nested box into the L-shape arm by 5m -> overlap = 5*60 = 300 m² > 0.5 m² -> FAIL
    doc["zones"][4]["footprint"] = _rect_nw(4125.0, 1240.0, 4200.0, 1300.0)
    rc2, report2, _ = _run_cli(tmp_path, doc)
    assert rc2 == 1
    assert _check_map(report2)["MM-S03"]["status"] == "FAIL"


def test_lake_island_hole_subtraction_and_stray_wet_area(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Place landmark zone squarely on the lake island [1500..1700, 2400..2600] -> 0 wet area!
    doc["zones"][3]["district_id"] = "district-teacup-meadows"
    doc["zones"][3]["footprint"] = _rect_nw(1540.0, 2440.0, 1660.0, 2560.0)
    doc["zones"][3]["anchor"] = [1600.0, 2500.0]
    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    assert _check_map(report)["MM-S04"]["status"] == "PASS"

    # Shift landmark zone partially off the island into lake water -> stray wet > 1 m² -> FAIL
    doc["zones"][3]["footprint"] = _rect_nw(1650.0, 2440.0, 1750.0, 2560.0)
    rc2, report2, _ = _run_cli(tmp_path, doc)
    assert rc2 == 1
    assert _check_map(report2)["MM-S04"]["status"] == "FAIL"


def test_bearing_sector_mismatch_fails_mm_g03(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["gates"][0]["compass"] = "N"  # Gate is due south of town anchor
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-G03"]["status"] == "FAIL"


def test_road_grade_hard_cap_vs_tier_cap_promotion(tmp_path: Path) -> None:
    # 1. Hard cap > 20%: FAIL even in --stage draft
    doc_hard, _ = make_valid_master_map(locked=False)
    doc_hard["roads"][0]["centreline"][1][2] = 55.0  # +21m over ~80m = ~26% > 20%
    rc_h, rep_h, _ = _run_cli(tmp_path, doc_hard, stage="draft")
    assert rc_h == 1
    assert _check_map(rep_h)["MM-RD03"]["status"] == "FAIL"

    # 2. Tier cap ▲ (15% on 'main' road where tier cap is 12%, hard cap 20%):
    # WARN (exit 0) in draft, FAIL (exit 1) in lock!
    doc_draft, _ = make_valid_master_map(locked=False)
    doc_draft["roads"][0]["centreline"][1][2] = 46.0  # +12m over ~80.4m = ~14.9%
    rc_d, rep_d, out_d = _run_cli(tmp_path, doc_draft, stage="draft")
    assert rc_d == 0, out_d
    assert _check_map(rep_d)["MM-RD03"]["status"] == "WARN"

    doc_lock, ledger = make_valid_master_map(locked=True)
    doc_lock["roads"][0]["centreline"][1][2] = 46.0
    # Recompute lock hash for mutated locked doc
    mm_sha = vmm.compute_master_map_sha256(doc_lock)
    doc_lock["lock"]["owner_signoff"]["master_map_sha256"] = mm_sha
    ledger[0]["master_map_sha256"] = mm_sha
    rc_l, rep_l, _ = _run_cli(tmp_path, doc_lock, stage="lock", ledger=ledger)
    assert rc_l == 1
    assert _check_map(rep_l)["MM-RD03"]["status"] == "FAIL"


def test_mm_s05_stage_promotion_warn_to_fail(tmp_path: Path) -> None:
    doc_draft, _ = make_valid_master_map(locked=False)
    # Shrink capital size_class max to 290m (town is 300m across -> violates MM-S05)
    doc_draft["size_classes"]["capital"]["max_across_m"] = 290
    rc_d, rep_d, out_d = _run_cli(tmp_path, doc_draft, stage="draft")
    assert rc_d == 0, out_d
    assert _check_map(rep_d)["MM-S05"]["status"] == "WARN"

    doc_lock, ledger = make_valid_master_map(locked=True)
    doc_lock["size_classes"]["capital"]["max_across_m"] = 290
    mm_sha = vmm.compute_master_map_sha256(doc_lock)
    doc_lock["lock"]["owner_signoff"]["master_map_sha256"] = mm_sha
    ledger[0]["master_map_sha256"] = mm_sha
    rc_l, rep_l, _ = _run_cli(tmp_path, doc_lock, stage="lock", ledger=ledger)
    assert rc_l == 1
    assert _check_map(rep_l)["MM-S05"]["status"] == "FAIL"


def test_river_downhill_violation_fails_mm_r01(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["rivers"][0]["centreline"][5][2] = 31.0  # rises uphill
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-R01"]["status"] == "FAIL"


def test_unbridged_road_water_crossing_fails_mm_r07(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Add a river crossing road-east-a around x=3420 without a bridge
    doc["rivers"].append(
        {
            "centreline": [
                [3420.0, 2200.0, 30.0, 6.0],
                [3420.0, 2600.0, 29.6, 6.0],
            ],
            "id": "creek-east-cross",
            "kind": "creek",
            "mouth": {"kind": "frame_outflow", "ref": None},
            "river_through": [],
            "source": {"kind": "spring", "ref": None},
            "waterfalls": [],
        }
    )
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-R07"]["status"] == "FAIL"


def test_road_shape_guardrail_sharp_bend_fails_mm_rd06(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Insert a sharp 90-degree hairpin dogleg in road-east-a
    doc["roads"][0]["centreline"] = [
        [3300.0, 2450.0, 34.0],
        [3420.0, 2450.0, 34.5],
        [3420.0, 2320.0, 35.0],
        [3550.0, 2400.0, 35.5],
    ]
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-RD06"]["status"] == "FAIL"


def test_canonical_lock_hash_mismatch_fails_mm_k02(tmp_path: Path) -> None:
    doc, ledger = make_valid_master_map(locked=True)
    ledger[0]["master_map_sha256"] = "f" * 64
    rc, report, _ = _run_cli(tmp_path, doc, stage="lock", ledger=ledger)
    assert rc == 1
    assert _check_map(report)["MM-K02"]["status"] == "FAIL"


def test_non_canonical_json_fails_mm_k01(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map(locked=False)
    # Compact JSON instead of indent=2 sort_keys=True
    rc, report, _ = _run_cli(tmp_path, raw_text=json.dumps(doc))
    assert rc == 1
    assert _check_map(report)["MM-K01"]["status"] == "FAIL"


# ---------------------------------------------------------------------------
# 5. Alle L1 / L2 / L3 Handoff Tests
# ---------------------------------------------------------------------------

def test_alle_l1_rejects_dot_plan_path_and_missing_file(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["zones"][0]["plan"] = {"path": ".", "sha256": ZERO_SHA}
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert "Alle L1" in "\n".join(_check_map(report)["MM-S01"]["details"]["errors"])

    # Valid-looking relative path that does not exist under --repo-root
    doc["zones"][0]["plan"] = {"path": "content/plans/missing.json", "sha256": ZERO_SHA}
    rc2, report2, _ = _run_cli(tmp_path, doc, repo_root=tmp_path)
    assert rc2 == 1
    assert "does not exist" in "\n".join(_check_map(report2)["MM-S01"]["details"]["errors"])


def test_alle_l2_invariants(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["size_classes"]["town"] = {"min_across_m": 250, "max_across_m": 140}
    doc["zones"][0]["level_range"] = [10, 1]
    doc["lock"]["tag"] = "contracts/v0.0.1"  # draft with non-null tag
    doc["gates"][0]["pair"] = None  # pair_kind='gate' with null pair
    doc["zones"][2]["datum"]["water_y"] = 99.0  # dry highland zone water_y > anchor_y
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    errs = "\n".join(_check_map(report)["MM-S01"]["details"]["errors"])
    assert "min_across_m" in errs
    assert "level_range" in errs
    assert "lock.tag" in errs
    assert "requires non-null pair" in errs
    assert "datum.water_y" in errs


def test_alle_l3_landmark_and_backdrop_size_class_null_or_valid(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Fixture already has landmark with size_class=None and backdrop with size_class="town"
    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    assert _check_map(report)["MM-S01"]["status"] == "PASS"
    assert _check_map(report)["MM-S05"]["status"] == "PASS"


# ---------------------------------------------------------------------------
# 6. Wave 4 Contract Locks & Reviewer Regression Tests
# ---------------------------------------------------------------------------

def test_closed_full_loop_edge_from_0_to_0_in_mm_l02(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Single-tag closed perimeter {from_index: 0, to_index: 0} on dry dungeon footprint -> PASS
    doc["zones"][2]["edges"] = [
        {"from_index": 0, "kind": "open", "shared_with": None, "to_index": 0}
    ]
    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    assert _check_map(report)["MM-L02"]["status"] == "PASS"

    # Closed perimeter tagged 'shore' on dry dungeon footprint -> FAIL (all 4 sides dry)
    doc["zones"][2]["edges"] = [
        {"from_index": 0, "kind": "shore", "shared_with": None, "to_index": 0}
    ]
    rc2, report2, _ = _run_cli(tmp_path, doc)
    assert rc2 == 1
    assert _check_map(report2)["MM-L02"]["status"] == "FAIL"


def test_instance_gate_inside_footprint_passes_mm_g01_and_outside_fails(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Add an interior 'instance' gate inside dungeon-kiln-cellar ([3800..3860, 2300..2360])
    # Anchor is [3830, 2330]; place instance gate at [3830, 2320] (10m north of anchor, 20m inside boundary!)
    doc["gates"].append(
        {
            "compass": "N",
            "heading_deg": 0.0,
            "id": "dungeon-kiln-cellar:gate-instance",
            "kind": "instance",
            "pair": None,
            "pair_kind": "instance",
            "pos": [3830.0, 2320.0],
            "road_id": None,
            "width_m": 4.0,
            "y": 34.0,
            "zone_id": "dungeon-kiln-cellar",
        }
    )
    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    assert _check_map(report)["MM-G01"]["status"] == "PASS"

    # Move instance gate outside the dungeon footprint (> 0.25m away) -> FAIL MM-G01
    doc["gates"][-1]["pos"] = [3830.0, 2295.0]
    rc2, report2, _ = _run_cli(tmp_path, doc)
    assert rc2 == 1
    assert _check_map(report2)["MM-G01"]["status"] == "FAIL"


def test_malformed_schema_types_exit_1_without_crashing(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    doc["gates"] = None
    doc["zones"][0]["edges"] = None
    doc["roads"][0]["tier"] = ["not-a-string"]
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-S01"]["status"] == "FAIL"

    # Missing required keys and unhashable list values across downstream checks
    doc2, _ = make_valid_master_map()
    del doc2["size_classes"]["capital"]["min_across_m"]
    del doc2["gates"][0]["heading_deg"]
    del doc2["gates"][0]["width_m"]
    del doc2["gates"][0]["y"]
    del doc2["portals"][0]["pos"]
    del doc2["lakes"][0]["surface_y"]
    doc2["zones"][0]["size_class"] = ["unhashable"]
    doc2["zones"][0]["district_id"] = ["unhashable"]
    doc2["gates"][1]["compass"] = ["N"]
    doc2["gates"][1]["zone_id"] = ["unhashable"]
    doc2["roads"][0]["from"] = ["unhashable"]
    rc2, report2, _ = _run_cli(tmp_path, doc2)
    assert rc2 == 1
    assert _check_map(report2)["MM-S01"]["status"] == "FAIL"


def test_district_spill_duplicate_id_and_trailing_newline_regex(tmp_path: Path) -> None:
    # 1. Footprint spills into neighbouring district while anchor stays inside declared district
    doc, _ = make_valid_master_map()
    # District boundary is x=3500; extend landmark [4100..4200] across to [3400..3600] with anchor at 3550
    doc["zones"][3]["footprint"] = _rect_nw(3400.0, 1200.0, 3600.0, 1300.0)
    doc["zones"][3]["anchor"] = [3550.0, 1250.0]
    rc, report, _ = _run_cli(tmp_path, doc)
    assert rc == 1
    assert _check_map(report)["MM-S06"]["status"] == "FAIL"

    # 2. Trailing newline in pattern-checked id rejected by MM-S01
    doc2, _ = make_valid_master_map()
    doc2["landmarks"][0]["id"] = "hb-golden-tree\n"
    rc2, report2, _ = _run_cli(tmp_path, doc2)
    assert rc2 == 1
    assert _check_map(report2)["MM-S01"]["status"] == "FAIL"


def test_repo_root_checks_mm_k03_and_mm_k04(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    mm_sha = vmm.compute_master_map_sha256(doc)
    fake_repo = tmp_path / "repo"
    (fake_repo / "scripts").mkdir(parents=True)
    (fake_repo / "scripts" / "clean_builder.py").write_text("print('ok')\n", encoding="utf-8")
    bundle_dir = fake_repo / "content" / "generated"
    bundle_dir.mkdir(parents=True)
    (bundle_dir / "world-spatial-bundle.json").write_text(
        json.dumps({"derived_from": {"master_map_sha256": mm_sha}}), encoding="utf-8"
    )
    rc, report, out = _run_cli(tmp_path, doc, repo_root=fake_repo)
    assert rc == 0, out
    cmap = _check_map(report)
    assert cmap["MM-K03"]["status"] == "PASS"
    assert cmap["MM-K04"]["status"] == "PASS"

    # Add a legacy reference in scripts/ -> MM-K04 FAIL
    (fake_repo / "scripts" / "bad_builder.py").write_text(
        "LEGACY = 'maro_bell_v2.json'\n", encoding="utf-8"
    )
    rc2, report2, _ = _run_cli(tmp_path, doc, repo_root=fake_repo)
    assert rc2 == 1
    assert _check_map(report2)["MM-K04"]["status"] == "FAIL"


@pytest.mark.parametrize(
    "regions_for, expected",
    [
        (lambda cid, sha: [{"id": cid, "master_map_sha256": sha}], "PASS"),
        (lambda cid, sha: [{"id": cid, "master_map_sha256": "0" * 64}], "FAIL"),
        (lambda cid, sha: [{"id": cid}], "FAIL"),
        (lambda cid, sha: [{"id": cid, "master_map_sha256": sha}, {"id": cid, "master_map_sha256": sha}], "FAIL"),
        (lambda cid, sha: ["not-a-dict", 7, None, {"id": "continent-99-other", "master_map_sha256": sha}], "FAIL"),
    ],
    ids=["match", "mismatch", "missing", "duplicate", "non-dict-and-missing-cid"],
)
def test_mm_k03_spatial_bundle_regions(tmp_path: Path, regions_for, expected: str) -> None:
    doc, _ = make_valid_master_map()
    mm_sha = vmm.compute_master_map_sha256(doc)
    fake_repo = tmp_path / "repo"
    (fake_repo / "scripts").mkdir(parents=True)
    bundle_dir = fake_repo / "content" / "generated"
    bundle_dir.mkdir(parents=True)
    (bundle_dir / "world-spatial-bundle.json").write_text(
        json.dumps({"regions": regions_for(doc["continent_id"], mm_sha)}), encoding="utf-8"
    )
    _, report, out = _run_cli(tmp_path, doc, repo_root=fake_repo)
    assert _check_map(report)["MM-K03"]["status"] == expected, out


# ---------------------------------------------------------------------------
# 7. Wave 6 Validator Parity Tests (M1-M3, L1 / Alle G1-G4)
# ---------------------------------------------------------------------------

def test_m1_road_portal_endpoints_and_shared_portal_mm_rd02_rd04(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Add two junctions near border portal canopy-causeway-crossing ([0.0, 4140.0])
    # and a vertical_anchor portal, then connect roads to both portals.
    doc["portals"].append(
        {
            "id": "buried-maw-descent",
            "kind": "vertical_anchor",
            "pos": [4500.0, 4000.0],
            "to_continent": "continent-11-buried-maw-underearth",
            "travel_mode": "chasm_descent",
            "y": 30.0,
        }
    )
    doc["junctions"].extend(
        [
            {"id": "junc-sw-a", "pos": [260.0, 4040.0], "y": 34.0},
            {"id": "junc-sw-b", "pos": [260.0, 4240.0], "y": 34.0},
            {"id": "junc-maw-approach", "pos": [4250.0, 3950.0], "y": 31.0},
        ]
    )
    doc["roads"].extend(
        [
            {
                "centreline": [
                    [260.0, 4040.0, 34.0],
                    [170.0, 4065.0, 33.9],
                    [85.0, 4098.0, 33.85],
                    [0.0, 4140.0, 33.8],
                ],
                "crossings": [],
                "from": "junc-sw-a",
                "id": "road-to-canopy-north",
                "tier": "main",
                "to": "canopy-causeway-crossing",
                "width_m": 8.0,
            },
            {
                "centreline": [
                    [260.0, 4240.0, 34.0],
                    [170.0, 4215.0, 33.9],
                    [85.0, 4182.0, 33.85],
                    [0.0, 4140.0, 33.8],
                ],
                "crossings": [],
                "from": "junc-sw-b",
                "id": "road-to-canopy-south",
                "tier": "main",
                "to": "canopy-causeway-crossing",
                "width_m": 8.0,
            },
            {
                "centreline": [
                    [4500.0, 4000.0, 30.0],
                    [4420.0, 3978.0, 30.3],
                    [4335.0, 3960.0, 30.6],
                    [4250.0, 3950.0, 31.0],
                ],
                "crossings": [],
                "from": "buried-maw-descent",
                "id": "road-from-maw-descent",
                "tier": "main",
                "to": "junc-maw-approach",
                "width_m": 8.0,
            },
        ]
    )
    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    cmap = _check_map(report)
    assert cmap["MM-RD02"]["status"] == "PASS"
    assert cmap["MM-RD04"]["status"] == "PASS"

    # Negative 1: Portal snap offset > 0.25m fails closed in MM-RD02
    doc_offset = copy.deepcopy(doc)
    doc_offset["roads"][-1]["centreline"][0] = [4500.5, 4000.0, 30.0]
    rc_off, rep_off, _ = _run_cli(tmp_path, doc_offset)
    assert rc_off == 1
    assert _check_map(rep_off)["MM-RD02"]["status"] == "FAIL"

    # Negative 2: Unknown endpoint id fails closed with updated error wording
    doc_unk = copy.deepcopy(doc)
    doc_unk["roads"][-1]["from"] = "nonexistent-portal"
    rc_unk, rep_unk, _ = _run_cli(tmp_path, doc_unk)
    assert rc_unk == 1
    rd02_errs = "\n".join(_check_map(rep_unk)["MM-RD02"]["details"]["errors"])
    assert "gate, junction, or portal" in rd02_errs

    # Negative 3: Two roads sharing a portal still fail MM-RD04 if they cross away from the portal
    doc_cross = copy.deepcopy(doc)
    doc_cross["roads"][-3]["centreline"] = [
        [260.0, 4040.0, 34.0],
        [160.0, 4220.0, 33.9],
        [80.0, 4195.0, 33.85],
        [0.0, 4140.0, 33.8],
    ]
    rc_cr, rep_cr, _ = _run_cli(tmp_path, doc_cross)
    assert rc_cr == 1
    assert _check_map(rep_cr)["MM-RD04"]["status"] == "FAIL"


def test_m2_mm_l02_river_through_exemption_and_strict_shore_and_g05(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Add a creek passing vertically through dungeon-kiln-cellar ([3800..3860, 2300..2360]) at x=3830
    # South of road-east-b? Wait: dungeon west gate is (3800, 2330); creek runs at x=3830 (east of gate).
    # Creek centreline: y=2200 -> 2299 -> 2330 -> 2361 -> 2460 (segments 1 & 2 span inside/crossing the walls).
    # Note segments 0 (2200->2299) and 3 (2361->2460) stay outside wall samples by > 0m? Wait:
    # Outward sample on north wall (y=2300) is at y=2298.5; on south wall (y=2360) is at y=2361.5.
    # Place vertex 1 at y=2290 and vertex 2 at y=2370 so segment 1 (2290->2370) is declared river_through!
    # Keep segment 0 (2150->2290) > 8.5m away from north wall sample (hw=3m) and segment 2 (2370->2500) > 8.5m from south.
    doc["zones"][2]["edges"] = [
        {"from_index": 0, "kind": "wall", "shared_with": None, "to_index": 2},
        {"from_index": 2, "kind": "open", "shared_with": None, "to_index": 0},
    ]
    creek = {
        "centreline": [
            [3830.0, 2150.0, 26.0, 6.0],
            [3830.0, 2290.0, 25.8, 6.0],
            [3830.0, 2370.0, 25.6, 6.0],
            [3830.0, 2500.0, 25.4, 6.0],
            [3830.0, 4914.0, 25.2, 6.0],
        ],
        "id": "creek-kiln-millrace",
        "kind": "creek",
        "mouth": {"kind": "frame_outflow", "ref": None},
        "river_through": [
            {"from_index": 1, "to_index": 2, "zone_id": "dungeon-kiln-cellar"},
        ],
        "source": {"kind": "spring", "ref": None},
        "waterfalls": [],
    }
    doc["rivers"].append(creek)

    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    cmap = _check_map(report)
    assert cmap["MM-L02"]["status"] == "PASS"
    assert cmap["MM-S04"]["status"] == "PASS"
    assert cmap["MM-R05"]["status"] == "PASS"

    # Negative 1: Without river_through for this zone, wall/open edges fail closed in MM-L02
    doc_no_rt = copy.deepcopy(doc)
    doc_no_rt["rivers"][-1]["river_through"] = []
    rc_nort, rep_nort, _ = _run_cli(tmp_path, doc_no_rt)
    assert rc_nort == 1
    assert _check_map(rep_nort)["MM-L02"]["status"] == "FAIL"

    # Negative 2: river_through declared for a DIFFERENT zone does not exempt dungeon-kiln-cellar
    doc_other_zone = copy.deepcopy(doc)
    doc_other_zone["rivers"][-1]["river_through"] = [
        {"from_index": 1, "to_index": 2, "zone_id": "town-lantern-hollow"},
    ]
    rc_oz, rep_oz, _ = _run_cli(tmp_path, doc_other_zone)
    assert rc_oz == 1
    assert _check_map(rep_oz)["MM-L02"]["status"] == "FAIL"

    # Negative 3: shore edge stays unexempted (river_through water counts as wet on a shore edge,
    # and a mostly-dry shore edge still fails MM-L02 while a wet shore edge passes)
    doc_shore = copy.deepcopy(doc)
    doc_shore["zones"][2]["edges"] = [
        {"from_index": 0, "kind": "shore", "shared_with": None, "to_index": 1},
    ]
    # North edge is 60m wide while creek is 6m wide (~10% wet < 50%) -> shore check still runs and fails
    rc_sh, rep_sh, _ = _run_cli(tmp_path, doc_shore)
    assert rc_sh == 1
    sh_errs = "\n".join(_check_map(rep_sh)["MM-L02"]["details"]["errors"])
    assert "edge tagged 'shore'" in sh_errs
    assert re.search(r"has only [1-9]\d*/", sh_errs) is not None

    # Positive shore edge on river_through: split north edge around the 6m creek [3828..3832]
    doc_shore_ok = copy.deepcopy(doc)
    doc_shore_ok["zones"][2]["footprint"] = [
        [3800.0, 2300.0],
        [3828.0, 2300.0],
        [3832.0, 2300.0],
        [3860.0, 2300.0],
        [3860.0, 2360.0],
        [3800.0, 2360.0],
    ]
    doc_shore_ok["zones"][2]["edges"] = [
        {"from_index": 0, "kind": "wall", "shared_with": None, "to_index": 1},
        {"from_index": 1, "kind": "shore", "shared_with": None, "to_index": 2},
        {"from_index": 2, "kind": "wall", "shared_with": None, "to_index": 0},
    ]
    rc_sh_ok, rep_sh_ok, out_sh_ok = _run_cli(tmp_path, doc_shore_ok)
    assert rc_sh_ok == 0, out_sh_ok
    assert _check_map(rep_sh_ok)["MM-L02"]["status"] == "PASS"

    # Negative 3b: Invalid river_through range does not exempt wall/open edges
    doc_bad_rt = copy.deepcopy(doc)
    doc_bad_rt["rivers"][-1]["river_through"] = [
        {"from_index": 1, "to_index": 99, "zone_id": "dungeon-kiln-cellar"},
    ]
    rc_brt, rep_brt, _ = _run_cli(tmp_path, doc_bad_rt)
    assert rc_brt == 1
    assert _check_map(rep_brt)["MM-L02"]["status"] == "FAIL"

    # Negative 4: MM-G05 stays strict (30m outward probe from land gate hitting river_through water fails)
    doc_g05 = copy.deepcopy(doc)
    # Move creek to x=3785 (15m west of dungeon-kiln-cellar:gate-west at [3800, 2330] heading W=270°)
    # and declare river_through spanning it
    doc_g05["rivers"][-1]["centreline"] = [
        [3785.0, 2200.0, 26.0, 6.0],
        [3785.0, 2310.0, 25.8, 6.0],
        [3785.0, 2360.0, 25.6, 6.0],
        [3785.0, 2500.0, 25.4, 6.0],
    ]
    rc_g05, rep_g05, _ = _run_cli(tmp_path, doc_g05)
    assert rc_g05 == 1
    assert _check_map(rep_g05)["MM-G05"]["status"] == "FAIL"

    # Negative 5: Lake water next to a wall edge is NEVER exempted even when zone has river_through
    doc_lake = copy.deepcopy(doc)
    # Place backdrop-east-meadow right next to lake north edge [1000..2400, 2100..2900] with wall facing lake
    doc_lake["zones"][4]["district_id"] = "district-teacup-meadows"
    doc_lake["zones"][4]["footprint"] = _rect_nw(1100.0, 1920.0, 1280.0, 2100.0)
    doc_lake["zones"][4]["anchor"] = [1190.0, 2010.0]
    doc_lake["zones"][4]["edges"] = [
        {"from_index": 2, "kind": "wall", "shared_with": None, "to_index": 3},
    ]
    doc_lake["rivers"][-1]["river_through"].append(
        {"from_index": 1, "to_index": 2, "zone_id": "backdrop-east-meadow"}
    )
    rc_lk, rep_lk, _ = _run_cli(tmp_path, doc_lake)
    assert rc_lk == 1
    assert _check_map(rep_lk)["MM-L02"]["status"] == "FAIL"


def test_m3_mm_g03_instance_gate_at_anchor_and_fail_closed_cases(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    # Positive: instance gate placed exactly at dungeon-kiln-cellar anchor [3830.0, 2330.0]
    doc["gates"].append(
        {
            "compass": "N",
            "heading_deg": 0.0,
            "id": "dungeon-kiln-cellar:instance",
            "kind": "instance",
            "pair": None,
            "pair_kind": "instance",
            "pos": [3830.0, 2330.0],
            "road_id": None,
            "width_m": 4.0,
            "y": 34.0,
            "zone_id": "dungeon-kiln-cellar",
        }
    )
    rc, report, out = _run_cli(tmp_path, doc)
    assert rc == 0, out
    assert _check_map(report)["MM-G03"]["status"] == "PASS"

    # Negative 1: instance gate at anchor with invalid compass tag still fails MM-G03
    doc_bad_c = copy.deepcopy(doc)
    doc_bad_c["gates"][-1]["compass"] = "UP"
    rc_bc, rep_bc, _ = _run_cli(tmp_path, doc_bad_c)
    assert rc_bc == 1
    assert _check_map(rep_bc)["MM-G03"]["status"] == "FAIL"
    assert "unknown compass tag" in "\n".join(_check_map(rep_bc)["MM-G03"]["details"]["errors"])

    # Negative 2: non-instance gate placed at zone anchor fails closed in MM-G03
    doc_land = copy.deepcopy(doc)
    doc_land["gates"][-1]["kind"] = "land"
    rc_ln, rep_ln, _ = _run_cli(tmp_path, doc_land)
    assert rc_ln == 1
    assert _check_map(rep_ln)["MM-G03"]["status"] == "FAIL"
    assert "coincides with zone anchor" in "\n".join(_check_map(rep_ln)["MM-G03"]["details"]["errors"])

    # Negative 3: displaced instance gate with wrong compass tag fails closed in MM-G03
    doc_disp = copy.deepcopy(doc)
    doc_disp["gates"][-1]["pos"] = [3830.0, 2320.0]  # 10m north of anchor
    doc_disp["gates"][-1]["compass"] = "S"
    rc_dp, rep_dp, _ = _run_cli(tmp_path, doc_disp)
    assert rc_dp == 1
    assert _check_map(rep_dp)["MM-G03"]["status"] == "FAIL"
    assert "disagrees with anchor->gate bearing" in "\n".join(
        _check_map(rep_dp)["MM-G03"]["details"]["errors"]
    )


def test_l1_mm_s01_topology_edge_contracts_and_without_topology(tmp_path: Path) -> None:
    def _c01_borders() -> list[dict[str, Any]]:
        return [
            {
                "id": "border-n",
                "kind": "land_border",
                "neighbour_continent": "continent-05-frostbound",
                "polyline": [[0.0, 0.0], [6144.0, 0.0]],
            },
            {
                "id": "border-ne",
                "kind": "cliff_rift",
                "neighbour_continent": "continent-03-shattered-halo",
                "polyline": [[6144.0, 0.0], [6144.0, 1000.0]],
            },
            {
                "id": "border-e",
                "kind": "cliff_rift",
                "neighbour_continent": "continent-02-clockwork-steppe",
                "polyline": [[6144.0, 1000.0], [6144.0, 4000.0]],
            },
            {
                "id": "border-se",
                "kind": "chasm",
                "neighbour_continent": None,
                "polyline": [[6144.0, 4000.0], [6144.0, 4914.0]],
            },
            {
                "id": "border-s",
                "kind": "chasm",
                "neighbour_continent": "continent-11-buried-maw-underearth",
                "polyline": [[0.0, 4914.0], [6144.0, 4914.0]],
            },
            {
                "id": "border-sw",
                "kind": "land_border",
                "neighbour_continent": "continent-04-verdant",
                "polyline": [[0.0, 3500.0], [0.0, 4914.0]],
            },
            {
                "id": "border-w",
                "kind": "land_border",
                "neighbour_continent": None,
                "polyline": [[0.0, 1500.0], [0.0, 3500.0]],
            },
            {
                "id": "border-nw",
                "kind": "land_border",
                "neighbour_continent": "continent-08-umbral",
                "polyline": [[0.0, 0.0], [0.0, 1500.0]],
            },
        ]

    # 1. With --topology: C01 borders including null on border-se and border-w PASS MM-S01
    doc, _ = make_valid_master_map()
    doc["borders"] = _c01_borders()
    rc, report, out = _run_cli(tmp_path, doc, topology=TOPOLOGY_PATH)
    cmap = _check_map(report)
    assert cmap["MM-S01"]["status"] == "PASS", cmap["MM-S01"]

    # 2. Missing expected neighbour on contracted border-e -> FAIL MM-S01
    doc_miss = copy.deepcopy(doc)
    doc_miss["borders"][2]["neighbour_continent"] = None
    rc_m, rep_m, _ = _run_cli(tmp_path, doc_miss, topology=TOPOLOGY_PATH)
    assert rc_m == 1
    assert _check_map(rep_m)["MM-S01"]["status"] == "FAIL"

    # 3. Unexpected neighbour on unbounded border-se -> FAIL MM-S01
    doc_unexp = copy.deepcopy(doc)
    doc_unexp["borders"][3]["neighbour_continent"] = "continent-02-clockwork-steppe"
    rc_u, rep_u, _ = _run_cli(tmp_path, doc_unexp, topology=TOPOLOGY_PATH)
    assert rc_u == 1
    assert _check_map(rep_u)["MM-S01"]["status"] == "FAIL"

    # 4. Wrong/unknown continent on contracted border-e -> FAIL MM-S01
    doc_wrong = copy.deepcopy(doc)
    doc_wrong["borders"][2]["neighbour_continent"] = "continent-99-unknown"
    rc_w, rep_w, _ = _run_cli(tmp_path, doc_wrong, topology=TOPOLOGY_PATH)
    assert rc_w == 1
    assert _check_map(rep_w)["MM-S01"]["status"] == "FAIL"

    # 5. Unknown border sector id when --topology is provided -> FAIL closed in MM-S01
    doc_sec = copy.deepcopy(doc)
    doc_sec["borders"][0]["id"] = "edge-north-land"
    rc_s, rep_s, _ = _run_cli(tmp_path, doc_sec, topology=TOPOLOGY_PATH)
    assert rc_s == 1
    s01_sec_errs = "\n".join(_check_map(rep_s)["MM-S01"]["details"]["errors"])
    assert "8-way compass sector" in s01_sec_errs

    # 6. Bidirectional edge_contracts (b == cid -> dir_8_b_to_a: a)
    mini_topo = {
        "regions": [
            {
                "id": "continent-01-hearthbloom-basin",
                "world_bbox_km": [5.376, 2.268, 11.52, 7.182],
                "sea_edges": [],
                "edge_types": {"W": "land"},
            }
        ],
        "edge_contracts": [
            {
                "a": "continent-08-umbral",
                "b": "continent-01-hearthbloom-basin",
                "dir_8_a_to_b": "E",
                "dir_8_b_to_a": "W",
                "border_type": "land",
            }
        ],
        "border_portals": [],
    }
    mini_topo_path = tmp_path / "mini-topo.json"
    mini_topo_path.write_text(json.dumps(mini_topo), encoding="utf-8")
    doc_bi, _ = make_valid_master_map()
    doc_bi["borders"] = [
        {
            "id": "border-w",
            "kind": "land_border",
            "neighbour_continent": "continent-08-umbral",
            "polyline": [[0.0, 0.0], [0.0, 4914.0]],
        },
        {
            "id": "border-e",
            "kind": "land_border",
            "neighbour_continent": None,
            "polyline": [[6144.0, 0.0], [6144.0, 4914.0]],
        },
    ]
    rc_bi, rep_bi, out_bi = _run_cli(tmp_path, doc_bi, topology=mini_topo_path)
    assert rc_bi == 0, out_bi
    assert _check_map(rep_bi)["MM-S01"]["status"] == "PASS"

    doc_bi_bad = copy.deepcopy(doc_bi)
    doc_bi_bad["borders"][0]["neighbour_continent"] = None
    rc_bib, rep_bib, _ = _run_cli(tmp_path, doc_bi_bad, topology=mini_topo_path)
    assert rc_bib == 1
    assert _check_map(rep_bib)["MM-S01"]["status"] == "FAIL"

    # 7. Without --topology: null on land_border/chasm/cliff_rift PASSES; non-null on sea_coast FAILS
    doc_notopo, _ = make_valid_master_map()
    doc_notopo["borders"][0]["neighbour_continent"] = None  # cliff_rift
    doc_notopo["borders"][1]["neighbour_continent"] = None  # chasm
    doc_notopo["borders"][2]["neighbour_continent"] = None  # land_border
    rc_nt, rep_nt, out_nt = _run_cli(tmp_path, doc_notopo, topology=None)
    assert rc_nt == 0, out_nt
    assert _check_map(rep_nt)["MM-S01"]["status"] == "PASS"

    doc_sea, _ = make_valid_master_map()
    doc_sea["borders"].append(
        {
            "id": "edge-sea-test",
            "kind": "sea_coast",
            "neighbour_continent": "continent-07-stormtide",
            "polyline": [[0.0, 0.0], [100.0, 0.0]],
        }
    )
    rc_sea, rep_sea, _ = _run_cli(tmp_path, doc_sea, topology=None)
    assert rc_sea == 1
    assert _check_map(rep_sea)["MM-S01"]["status"] == "FAIL"
    assert "sea_coast" in "\n".join(_check_map(rep_sea)["MM-S01"]["details"]["errors"])

    # 8. Non-dict --topology JSON exits 2 cleanly (INCOMPLETE) instead of crashing
    bad_topo_path = tmp_path / "bad-topo.json"
    bad_topo_path.write_text("[]", encoding="utf-8")
    rc_bt, rep_bt, _ = _run_cli(tmp_path, doc, topology=bad_topo_path)
    assert rc_bt == 2
    assert rep_bt["status"] == "INCOMPLETE"



# ---------------------------------------------------------------------------
# MM-G02: shared-border vs corridor / fan-in gate pairing contract
# ---------------------------------------------------------------------------

SOUTH, NORTH, EAST, WEST = 0, 1, 2, 3


def _g02(doc: dict[str, Any]) -> dict[str, Any]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    report = vmm.validate_master_map(doc, vmm.canonical_json_bytes(doc), schema)
    return _check_map(report)["MM-G02"]


def _add_fanin_gate(doc: dict[str, Any], *, road_width: float = 8.05) -> dict[str, Any]:
    gate = copy.deepcopy(doc["gates"][WEST])
    gate.update(id="dungeon-kiln-cellar:gate-north", road_id="road-east-c")
    road = copy.deepcopy(doc["roads"][1])
    road.update(id="road-east-c", to=gate["id"], width_m=road_width)
    doc["gates"].append(gate)
    doc["roads"].append(road)
    return gate


def test_mm_g02_valid_fixture_counts_shared_border_and_corridor() -> None:
    doc, _ = make_valid_master_map()
    g02 = _g02(doc)
    assert g02["status"] == "PASS", g02
    assert g02["details"]["shared_border_gates"] == 2
    assert g02["details"]["corridor_fanin_gates"] == 2
    for key in ("instance_gates", "border_portal_gates", "lake_gates", "null_pair_gates"):
        assert g02["details"][key] == 0


@pytest.mark.parametrize(
    ("mutate", "needle"),
    [
        (lambda d: d["gates"][NORTH].update(pair=d["gates"][EAST]["id"]), "is not reciprocal"),
        (lambda d: d["gates"][NORTH].update(heading_deg=10.5), "off opposite"),
        (lambda d: d["gates"][NORTH].update(width_m=8.0002), "widths"),
        (lambda d: d["gates"][NORTH].update(y=34.06), "heights"),
        (lambda d: d["gates"][NORTH].update(heading_deg="north"), "non-numeric shared-border"),
        (lambda d: d["gates"][NORTH].update(y=None), "non-numeric shared-border"),
    ],
)
def test_mm_g02_shared_border_pair_fails_closed(mutate: Any, needle: str) -> None:
    doc, _ = make_valid_master_map()
    mutate(doc)
    g02 = _g02(doc)
    assert g02["status"] == "FAIL"
    assert any(needle in e for e in g02["details"]["errors"]), g02


def test_mm_g02_corridor_fanin_non_reciprocal_passes() -> None:
    doc, _ = make_valid_master_map()
    _add_fanin_gate(doc)
    g02 = _g02(doc)
    assert g02["status"] == "PASS", g02
    assert g02["details"]["corridor_fanin_gates"] == 3


@pytest.mark.parametrize(
    ("mutate", "needle"),
    [
        (lambda d, g: g.update(road_id=None), "road_id None not found"),
        (lambda d, g: g.update(road_id="road-missing"), "not found"),
        (lambda d, g: g.update(road_id="road-east-a"), "does not end at this gate"),
        (lambda d, g: d["roads"][-1].update(width_m=8.11), "±0.10m"),
        (lambda d, g: d["roads"][-1].update(width_m="wide"), "not a finite number"),
        (lambda d, g: g.update(width_m="8m"), "not a finite number"),
    ],
)
def test_mm_g02_corridor_fanin_fails_closed(mutate: Any, needle: str) -> None:
    doc, _ = make_valid_master_map()
    gate = _add_fanin_gate(doc)
    mutate(doc, gate)
    g02 = _g02(doc)
    assert g02["status"] == "FAIL"
    assert any(needle in e for e in g02["details"]["errors"]), g02


def test_mm_g02_reciprocal_corridor_width_parity_is_strict() -> None:
    doc, _ = make_valid_master_map()
    doc["gates"][WEST]["width_m"] = 8.05
    doc["roads"][1]["width_m"] = 8.05
    g02 = _g02(doc)
    assert g02["status"] == "FAIL"
    assert any("reciprocal corridor widths" in e for e in g02["details"]["errors"]), g02


@pytest.mark.parametrize(
    ("mutate", "needle"),
    [
        (lambda d: d["gates"][EAST].update(pair=d["gates"][EAST]["id"]), "paired with itself"),
        (lambda d: d["gates"][EAST].update(pair_kind="teleport"), "unknown pair_kind 'teleport'"),
        (lambda d: d["gates"][EAST].update(pair_kind=None), "unknown pair_kind None"),
        (lambda d: d["gates"][EAST].update(zone_id=7), "non-string zone_id"),
        (lambda d: d["gates"][EAST].update(pair=None), "paired gate None not found"),
    ],
)
def test_mm_g02_self_pair_unknown_kind_and_malformed_fail_closed(mutate: Any, needle: str) -> None:
    doc, _ = make_valid_master_map()
    mutate(doc)
    g02 = _g02(doc)
    assert g02["status"] == "FAIL"
    assert any(needle in e for e in g02["details"]["errors"]), g02


def test_mm_g02_null_pair_counted() -> None:
    doc, _ = make_valid_master_map()
    doc["gates"][EAST]["pair"] = None
    assert _g02(doc)["details"]["null_pair_gates"] == 1


# ---------------------------------------------------------------------------
# F-429 (#583): MM-L07 cross-scale water parity, MM-R08 wet terminal contact,
# MM-K04 tracked waivers, frozen Maro Bell replay and per-rule corpus parity
# ---------------------------------------------------------------------------

_SCHEMA_DOC = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
C01_MASTER = REPO_ROOT / "content" / "studio" / "maps" / "master" / "continent-01-hearthbloom-basin.master-map.json"
MAP_FORGE_FROZEN = "690b64e"
D01_PLAN = "tests/fixtures/towns/maro_bell_v3_town_s0b.json"
# Locked M5 input: the frozen C01 master map the spec measured (sha256 589f4141…), pinned in svc history.
FROZEN_MASTER_COMMIT = "cff09aa1"
FROZEN_MASTER_SHA256 = "589f4141c6c5f2e4694aec75c4411ef0597652309d5d161cc9b2bb32255fc8f1"
D01_CONTRACT = "world-map/atlas-inspector/contracts/maro-bell-d01.boundary-zoning.json"
WATER_STEP = 24.8


def _validate(doc: dict[str, Any], **kw: Any) -> dict[str, dict[str, Any]]:
    report = vmm.validate_master_map(doc, vmm.canonical_json_bytes(doc), _SCHEMA_DOC, **kw)
    return _check_map(report)


def _lake_corner_zone(doc: dict[str, Any], footprint: list[list[float]]) -> str:
    """Move the landmark zone over the synthetic lake so its footprint holds master water."""
    doc["zones"][3]["footprint"] = footprint
    return doc["zones"][3]["id"]


def _l07(doc: dict[str, Any], zid: str, water: list[list[list[float]]]) -> dict[str, Any]:
    plan = {"water": [{"id": f"w{i}", "y": WATER_STEP, "polygon": poly} for i, poly in enumerate(water)]}
    return _validate(doc, zone_plan_overrides={zid: (plan, None)})["MM-L07"]


def test_mm_l07_bidirectional_water_parity_thresholds() -> None:
    doc, _ = make_valid_master_map()
    zid = _lake_corner_zone(doc, _rect_nw(900.0, 2000.0, 1100.0, 2200.0))
    lake_part = _rect_nw(1000.0, 2100.0, 1100.0, 2200.0)

    exact = _l07(doc, zid, [lake_part])
    assert exact["status"] == "PASS", exact
    assert exact["details"]["zones"][zid]["zone_minus_master_m2"] == pytest.approx(0.0, abs=1e-6)

    extra_zone = _l07(doc, zid, [lake_part, _rect_nw(950.0, 2150.0, 990.0, 2150.05)])
    assert extra_zone["status"] == "FAIL"
    assert extra_zone["details"]["zones"][zid]["zone_minus_master_m2"] == pytest.approx(2.0, abs=1e-3)
    assert "zone water not in master 2.00 m²" in extra_zone["details"]["errors"][0]

    extra_master = _l07(doc, zid, [_rect_nw(1000.0, 2100.0, 1100.0, 2199.98)])
    assert extra_master["status"] == "FAIL"
    assert extra_master["details"]["zones"][zid]["master_minus_zone_m2"] == pytest.approx(2.0, abs=1e-3)

    under = _l07(doc, zid, [_rect_nw(1000.0, 2100.0, 1100.0, 2199.991)])
    assert under["status"] == "PASS", under
    assert under["details"]["zones"][zid]["master_minus_zone_m2"] == pytest.approx(0.9, abs=1e-3)


def test_mm_l07_subtracts_islands_from_master_water() -> None:
    doc, _ = make_valid_master_map()
    zid = _lake_corner_zone(doc, _rect_nw(1450.0, 2350.0, 1550.0, 2450.0))  # 2500 m² over the island
    whole = _l07(doc, zid, [_rect_nw(1450.0, 2350.0, 1550.0, 2450.0)])
    assert whole["status"] == "FAIL"
    assert whole["details"]["zones"][zid]["zone_minus_master_m2"] == pytest.approx(2500.0, abs=1e-3)
    l_shape = [[1450.0, 2350.0], [1550.0, 2350.0], [1550.0, 2400.0], [1500.0, 2400.0], [1500.0, 2450.0], [1450.0, 2450.0]]
    assert _l07(doc, zid, [l_shape])["status"] == "PASS"


def test_mm_l07_skips_without_zone_plans_and_r08_passes_on_valid_fixture() -> None:
    doc, _ = make_valid_master_map()
    cmap = _validate(doc)
    assert cmap["MM-L07"]["status"] == "SKIP"
    assert cmap["MM-R08"]["status"] == "PASS", cmap["MM-R08"]


def _set_inflow_tail(doc: dict[str, Any], *tail: tuple[float, float]) -> None:
    cl = doc["rivers"][0]["centreline"]
    doc["rivers"][0]["centreline"] = cl[:-1] + [[x, y, WATER_STEP, 20.0] for x, y in tail]


@pytest.mark.parametrize(
    "tail, expected",
    [
        (((1700.0, 2095.0),), "FAIL"),  # 5 m short of the shore
        (((1700.0, 2099.7),), "FAIL"),  # 0.3 m short: 0.25 m is vertex snapping, never contact
        (((1700.0, 2100.0),), "PASS"),  # on the shoreline
        (((1700.0, 2150.0),), "PASS"),  # inside the lake
        (((1650.0, 2950.0),), "PASS"),  # terminal segment crosses the shoreline
        (((1600.0, 2450.0), (1600.0, 2500.0)), "FAIL"),  # terminal segment inside the island (islands subtracted)
    ],
)
def test_mm_r08_master_river_mouth_wet_contact(tail: tuple[tuple[float, float], ...], expected: str) -> None:
    doc, _ = make_valid_master_map()
    _set_inflow_tail(doc, *tail)
    r08 = _validate(doc)["MM-R08"]
    assert r08["status"] == expected, r08
    if expected == "FAIL":
        assert "river hearthbloom-basin-inflow: mouth terminal" in r08["details"]["errors"][0]


def test_mm_r08_frame_outflow_must_meet_frame() -> None:
    doc, _ = make_valid_master_map()
    doc["rivers"][1]["centreline"][-1][0] = 0.3
    r08 = _validate(doc)["MM-R08"]
    assert r08["status"] == "FAIL"
    assert "river glaze-river: mouth terminal is 0.30 m short of receiver frame_outflow" in r08["details"]["errors"][0]


@pytest.mark.parametrize(
    "row, expected, needle",
    [
        ({"polygon": _rect_nw(950.0, 2150.0, 1010.0, 2160.0)}, "PASS", ""),  # legacy row touching the lake
        ({"polygon": _rect_nw(940.0, 2150.0, 995.0, 2160.0)}, "FAIL", "no receiver field and no wet contact (nearest lake:hearthbloom-great-lake 5.00 m)"),
        ({"polygon": _rect_nw(940.0, 2150.0, 995.0, 2160.0), "receiver": {"kind": "lake", "ref": "hearthbloom-great-lake"}}, "FAIL", "5.00 m short of declared receiver lake:hearthbloom-great-lake"),
        ({"polygon": _rect_nw(940.0, 2150.0, 995.0, 2160.0), "receiver": {"kind": "frame_outflow", "ref": None}}, "FAIL", "declared frame_outflow does not meet the continent frame"),
        ({"polygon": _rect_nw(990.0, 2150.0, 1010.0, 2160.0), "receiver": {"kind": "lake", "ref": "nope-lake"}}, "FAIL", "declared receiver lake:nope-lake not found"),
    ],
)
def test_mm_r08_zone_water_rows_legacy_and_declared_receivers(row: dict[str, Any], expected: str, needle: str) -> None:
    doc, _ = make_valid_master_map()
    zid = _lake_corner_zone(doc, _rect_nw(900.0, 2000.0, 1100.0, 2200.0))
    plan = {"water": [{"id": "chan", "y": WATER_STEP, **row}]}
    r08 = _validate(doc, zone_plan_overrides={zid: (plan, None)})["MM-R08"]
    assert r08["status"] == expected, r08
    if needle:
        assert any(e.startswith(f"{zid}/chan: ") and needle in e for e in r08["details"]["errors"]), r08


def _edge_zone_r08(row: dict[str, Any]) -> tuple[str, dict[str, dict[str, Any]]]:
    doc, _ = make_valid_master_map()
    zid = _lake_corner_zone(doc, _rect_nw(0.0, 1000.0, 200.0, 1200.0))
    return zid, _validate(doc, zone_plan_overrides={zid: ({"water": [{"id": "edge", "y": WATER_STEP, **row}]}, None)})


def test_mm_r08_undeclared_row_meeting_frame_is_not_frame_outflow() -> None:
    zid, cmap = _edge_zone_r08({"polygon": _rect_nw(0.0, 1050.0, 50.0, 1100.0)})
    assert cmap["MM-R08"]["status"] == "FAIL"
    assert any(e.startswith(f"{zid}/edge: no receiver field and no wet contact") for e in cmap["MM-R08"]["details"]["errors"])


def test_mm_r08_alle_undeclared_0_4_m2_frame_strip_fails() -> None:
    """Alle repro: a 0.4 m² strip on the frame edge slips under MM-L07 and must still fail MM-R08."""
    zid, cmap = _edge_zone_r08({"polygon": _rect_nw(0.0, 1050.0, 0.4, 1051.0)})
    assert cmap["MM-L07"]["status"] == "PASS"
    assert cmap["MM-L07"]["details"]["zones"][zid]["zone_minus_master_m2"] == pytest.approx(0.4, abs=1e-3)
    assert cmap["MM-R08"]["status"] == "FAIL"
    assert any(e.startswith(f"{zid}/edge: no receiver field and no wet contact") for e in cmap["MM-R08"]["details"]["errors"])


def test_mm_r08_declared_frame_outflow_meeting_frame_passes() -> None:
    zid, cmap = _edge_zone_r08({"polygon": _rect_nw(0.0, 1050.0, 50.0, 1100.0), "receiver": {"kind": "frame_outflow", "ref": None}})
    assert cmap["MM-R08"]["status"] == "PASS", cmap["MM-R08"]
    assert cmap["MM-R08"]["details"]["contacts"][f"{zid}/edge"] == "frame_outflow"


@pytest.mark.parametrize(
    "receiver, needle",
    [
        (None, "malformed receiver None"),
        ("frame_outflow", "malformed receiver 'frame_outflow'"),
        ({"kind": "ocean", "ref": None}, "malformed receiver"),
        ({"kind": "frame_outflow"}, "malformed receiver"),  # an omitted ref is not ref null
        ({"kind": "frame_outflow", "ref": "x"}, "frame_outflow receiver must have ref null"),
        ({"kind": "lake", "ref": 5}, "lake receiver needs a string ref"),
        ({"kind": "lake", "ref": "hearthbloom-great-lake", "via": "x"}, "malformed receiver"),
    ],
)
def test_mm_r08_malformed_receivers_fail(receiver: Any, needle: str) -> None:
    zid, cmap = _edge_zone_r08({"polygon": _rect_nw(100.0, 1050.0, 150.0, 1100.0), "receiver": receiver})
    r08 = cmap["MM-R08"]
    assert r08["status"] == "FAIL", r08
    assert any(e.startswith(f"{zid}/edge: ") and needle in e for e in r08["details"]["errors"]), r08


@pytest.mark.parametrize(
    "tail, expected",
    [
        (((1600.0, 2400.0), (1600.0, 2500.0)), "FAIL"),  # dry-side: island edge into the island
        (((1500.0, 2450.0), (1600.0, 2450.0)), "FAIL"),  # dry-side: along/into island only
        (((1600.0, 2500.0), (1450.0, 2500.0)), "PASS"),  # leaves the island into open water
        (((1450.0, 2500.0), (1500.0, 2500.0)), "PASS"),  # from water onto the island shore
    ],
)
def test_mm_r08_island_tangent_is_not_contact(tail: tuple[tuple[float, float], ...], expected: str) -> None:
    doc, _ = make_valid_master_map()
    _set_inflow_tail(doc, *tail)
    r08 = _validate(doc)["MM-R08"]
    assert r08["status"] == expected, r08


def _fake_repo_with_waived_hits(root: Path) -> Path:
    for rel, legacy, _, _ in vmm.MM_K04_TRACKED_WAIVERS:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(f"PLAN = '{legacy}'\n")
    return root


def test_mm_k04_inline_waivers_are_the_ten_tracked_tuples() -> None:
    waivers = vmm.MM_K04_TRACKED_WAIVERS
    assert len(waivers) == 10
    assert len({(w[0], w[1]) for w in waivers}) == 10
    assert all(w[2] == "task:TASK-ATLASWORLD-3-REPO-SPLIT" and w[3] for w in waivers)


def test_mm_k04_waived_pass_unwaived_fail_and_missing_ref_fail(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    repo = _fake_repo_with_waived_hits(tmp_path / "repo")
    k04 = _validate(doc, repo_root=repo)["MM-K04"]
    assert k04["status"] == "PASS", k04
    assert len(k04["details"]["waived"]) == 10

    (repo / "tools" / "town_pipeline_v3" / "new_builder.py").write_text("P = 'maro_bell_v2.json'\n", encoding="utf-8")
    k04 = _validate(doc, repo_root=repo)["MM-K04"]
    assert k04["status"] == "FAIL"
    assert k04["details"]["hits"] == ["tools/town_pipeline_v3/new_builder.py references legacy plan maro_bell_v2.json"]

    (repo / "tools" / "town_pipeline_v3" / "new_builder.py").unlink()
    no_ref = tuple((f, p, "" if i == 0 else ref, why) for i, (f, p, ref, why) in enumerate(vmm.MM_K04_TRACKED_WAIVERS))
    k04 = _validate(doc, repo_root=repo, k04_waivers=no_ref)["MM-K04"]
    assert k04["status"] == "FAIL"
    assert any("no non-empty tracked_ref" in h for h in k04["details"]["hits"]), k04

    wrong_ref = tuple((f, p, "task:OTHER" if i == 0 else ref, why) for i, (f, p, ref, why) in enumerate(vmm.MM_K04_TRACKED_WAIVERS))
    k04 = _validate(doc, repo_root=repo, k04_waivers=wrong_ref)["MM-K04"]
    assert k04["status"] == "FAIL"
    assert any("tracked_ref must be task:TASK-ATLASWORLD-3-REPO-SPLIT" in h for h in k04["details"]["hits"]), k04


def test_mm_k04_reports_stale_waivers(tmp_path: Path) -> None:
    doc, _ = make_valid_master_map()
    repo = _fake_repo_with_waived_hits(tmp_path / "repo")
    (repo / "tools" / "town_pipeline_v3" / "baseline_v2.py").write_text("print('cleaned')\n", encoding="utf-8")
    k04 = _validate(doc, repo_root=repo)["MM-K04"]
    assert k04["status"] == "PASS"
    assert k04["details"]["stale_waivers"] == ["tools/town_pipeline_v3/baseline_v2.py -> maro_bell_v2.json has 0 hits"]


def test_c01_master_map_draft_with_repo_root_and_topology_exits_0(tmp_path: Path) -> None:
    out = tmp_path / "c01.json"
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), "--master-map", str(C01_MASTER), "--stage", "draft",
         "--repo-root", str(REPO_ROOT), "--topology", str(TOPOLOGY_PATH), "--json-out", str(out)],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    cmap = _check_map(json.loads(out.read_text(encoding="utf-8")))
    assert cmap["MM-K04"]["status"] == "PASS" and len(cmap["MM-K04"]["details"]["waived"]) == 10
    assert cmap["MM-R08"]["status"] == "PASS"


def _map_forge_root() -> Path:
    porcelain = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "worktree", "list", "--porcelain"], capture_output=True, text=True, check=True
    ).stdout
    main_root = Path(porcelain.splitlines()[0].removeprefix("worktree "))
    return main_root.parent / "atlas-map-forge"


@pytest.fixture(scope="module")
def frozen_map_forge(tmp_path_factory: pytest.TempPathFactory) -> Path:
    forge = _map_forge_root()
    has = subprocess.run(["git", "-C", str(forge), "cat-file", "-e", f"{MAP_FORGE_FROZEN}^{{commit}}"], capture_output=True)
    if has.returncode != 0:
        # Gate 1 runs on a machine with the sibling forge; only a CI runner without it may skip.
        reason = f"map-forge {MAP_FORGE_FROZEN} not available at {forge}"
        if os.environ.get("CI"):
            pytest.skip(reason)
        pytest.fail(reason)
    dest = tmp_path_factory.mktemp("map-forge-690b64e")
    archive = subprocess.run(["git", "-C", str(forge), "archive", MAP_FORGE_FROZEN], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)
    return dest


@pytest.fixture(scope="module")
def frozen_master(tmp_path_factory: pytest.TempPathFactory) -> Path:
    rel = C01_MASTER.relative_to(REPO_ROOT).as_posix()
    got = subprocess.run(["git", "-C", str(REPO_ROOT), "show", f"{FROZEN_MASTER_COMMIT}:{rel}"], capture_output=True)
    if got.returncode != 0:
        reason = f"frozen master {FROZEN_MASTER_COMMIT}:{rel} not in this clone"
        if os.environ.get("CI"):
            pytest.skip(reason)
        pytest.fail(reason)
    assert hashlib.sha256(got.stdout).hexdigest() == FROZEN_MASTER_SHA256
    out = tmp_path_factory.mktemp("frozen-master") / "continent-01-hearthbloom-basin.master-map.json"
    out.write_bytes(got.stdout)
    return out


def _corpus(forge: Path, tmp: Path) -> dict[str, Path]:
    plan = json.loads((forge / D01_PLAN).read_text(encoding="utf-8"))
    dry = tmp / "maro_bell_dry.json"
    dry.write_text(json.dumps({**plan, "water": []}), encoding="utf-8")
    return {"maro_bell_prefix": forge / D01_PLAN, "maro_bell_dry": dry}


def _svc_rules(
    forge: Path, master: Path, plan: Path, out: Path, *, full: bool
) -> tuple[dict[str, dict[str, Any]], float, int]:
    import time

    cmd = [sys.executable, str(VALIDATOR), "--master-map", str(master), "--stage", "draft", "--json-out", str(out),
           "--zone-plan-override", f"town-lantern-hollow={plan}:{forge / D01_CONTRACT}"]
    if full:
        cmd += ["--repo-root", str(REPO_ROOT), "--topology", str(TOPOLOGY_PATH)]
    t0 = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return _check_map(json.loads(out.read_text(encoding="utf-8"))), time.monotonic() - t0, proc.returncode


def _crosscheck_water_row(forge: Path, master: Path, plan: Path, out: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, str(forge / "scripts" / "world-inspector" / "verify_world_zone_crosscheck.py"),
         "--master-map", str(master), "--plan", str(plan), "--contract", str(forge / D01_CONTRACT),
         "--allow-no-world", "--out", str(out)],
        capture_output=True, text=True, check=False, cwd=forge,
    )
    assert out.is_file(), proc.stdout + proc.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    return next(f for f in report["findings"] if f["id"] == "d1_mm_s04_water")


def test_frozen_maro_bell_replay_fails_l07_and_r08_under_10s(
    frozen_map_forge: Path, frozen_master: Path, tmp_path: Path
) -> None:
    rules, seconds, rc = _svc_rules(
        frozen_map_forge, frozen_master, frozen_map_forge / D01_PLAN, tmp_path / "r.json", full=True
    )
    assert rc == 1
    assert seconds < 10.0, f"replay took {seconds:.1f}s"
    l07 = rules["MM-L07"]
    assert l07["status"] == "FAIL"
    assert l07["details"]["zones"]["town-lantern-hollow"]["zone_minus_master_m2"] == pytest.approx(6120.76, abs=0.05)
    r08 = rules["MM-R08"]
    assert r08["status"] == "FAIL"
    zone_errors = [e for e in r08["details"]["errors"] if e.startswith("town-lantern-hollow/")]
    assert sorted(e.split(":")[0] for e in zone_errors) == [
        "town-lantern-hollow/river_east_reach",
        "town-lantern-hollow/river_south_bend",
        "town-lantern-hollow/river_west_reach",
    ]
    assert all("no receiver field and no wet contact" in e for e in zone_errors)
    # MM-K03 compares the live spatial bundle with the map under test; a frozen map only matches until the live map moves.
    fails = {k: v["status"] for k, v in rules.items() if v["status"] == "FAIL" and k != "MM-K03"}
    assert fails == {"MM-L07": "FAIL", "MM-R08": "FAIL"}


# map-forge 690b64e folds MM-S04 water, wet contact and level drift into one d1_mm_s04_water row;
# only the MM-L07 areas are exposed separately (its metrics). The rest stays pending until Zoni splits them.
CROSSCHECK_PENDING = {
    "MM-S04": "pending: crosscheck has no per-zone stray-wet-area row (d1_mm_s04_water is the D01 waterDiff)",
    "MM-R08": "pending: crosscheck folds wet contact into d1_mm_s04_water; no per-rule verdict",
}


def test_m5_per_rule_corpus_parity_with_crosscheck(frozen_map_forge: Path, frozen_master: Path, tmp_path: Path) -> None:
    parity: dict[str, dict[str, str]] = {}
    for case, plan in _corpus(frozen_map_forge, tmp_path).items():
        rules, _, _ = _svc_rules(frozen_map_forge, frozen_master, plan, tmp_path / f"{case}.svc.json", full=False)
        row = _crosscheck_water_row(frozen_map_forge, frozen_master, plan, tmp_path / f"{case}.xc.json")
        m = row["metrics"]
        l07 = rules["MM-L07"]["details"]["zones"]["town-lantern-hollow"]
        assert l07["zone_minus_master_m2"] == pytest.approx(m["d01_minus_master_m2"], abs=0.01), case
        assert l07["master_minus_zone_m2"] == pytest.approx(m["master_minus_d01_m2"], abs=0.01), case
        xc_l07 = "FAIL" if max(m["d01_minus_master_m2"], m["master_minus_d01_m2"]) > 1.0 else "PASS"
        assert rules["MM-L07"]["status"] == xc_l07, case
        parity[case] = {"MM-L07": f"match {xc_l07}", **CROSSCHECK_PENDING}
    assert parity["maro_bell_prefix"]["MM-L07"] == "match FAIL"
    assert parity["maro_bell_dry"]["MM-L07"] == "match PASS"


def test_mm_r08_river_mouth_cannot_name_itself() -> None:
    doc, _ = make_valid_master_map()
    doc["rivers"][0]["mouth"] = {"kind": "river", "ref": "hearthbloom-basin-inflow"}
    _set_inflow_tail(doc, (1700.0, 2050.0))
    r08 = _validate(doc)["MM-R08"]
    assert r08["status"] == "FAIL"
    assert "river hearthbloom-basin-inflow: mouth receiver is the river itself" in r08["details"]["errors"]


@pytest.mark.parametrize(
    "plan, needle",
    [
        ({"roads": []}, "plan has no water list"),
        ({"water": {"w": 1}}, "plan has no water list"),
        ({"water": ["not-a-row"]}, "is not an object"),
    ],
)
def test_mm_l07_malformed_plan_fails_not_dry(plan: dict[str, Any], needle: str) -> None:
    doc, _ = make_valid_master_map()
    zid = doc["zones"][0]["id"]  # dry town: a malformed plan must not read as matching dry land
    l07 = _validate(doc, zone_plan_overrides={zid: (plan, None)})["MM-L07"]
    assert l07["status"] == "FAIL"
    assert any(needle in e for e in l07["details"]["errors"]), l07


# ---------------------------------------------------------------------------
# Alle #583 R2 (audit 583-f9b4b490): no declared zone water row may leave MM-R08 unaccounted
# ---------------------------------------------------------------------------

LAKE_RECEIVER = {"kind": "lake", "ref": "hearthbloom-great-lake"}
R2_FOOTPRINT = _rect_nw(900.0, 2000.0, 1100.0, 2200.0)  # holds the lake's NW corner [1000..1100]x[2100..2200]
R2_U_FOOTPRINT = [
    [900.0, 2000.0], [1100.0, 2000.0], [1100.0, 2200.0], [1040.0, 2200.0],
    [1040.0, 2050.0], [960.0, 2050.0], [960.0, 2200.0], [900.0, 2200.0],
]  # fmt: skip


def _r2_row(rid: str, polygon: list[list[float]], **extra: Any) -> dict[str, Any]:
    return {"id": rid, "y": WATER_STEP, "polygon": polygon, **extra}


def _r2_zone(
    rows: list[Any], *, footprint: list[list[float]] | None = None, contract: dict[str, Any] | None = None
) -> tuple[str, dict[str, dict[str, Any]]]:
    doc, _ = make_valid_master_map()
    zid = _lake_corner_zone(doc, footprint or R2_FOOTPRINT)
    return zid, _validate(doc, zone_plan_overrides={zid: ({"water": rows}, contract)})


@pytest.mark.parametrize(
    "rows, kw, expected, needle, ledger",
    [
        ([], {}, "PASS", "", (0, 0)),  # dry control: an empty list is intentional
        ([_r2_row("part", _rect_nw(1000.0, 2100.0, 1300.0, 2200.0))], {}, "PASS", "", (1, 1)),  # legit partial overlap
        ([_r2_row("sliver", _rect_nw(1099.9999, 2100.0, 1150.0, 2200.0))], {}, "PASS", "", (1, 1)),  # 0.01 m² inside, wet
        ([_r2_row("multi", _rect_nw(900.0, 2150.0, 1100.0, 2160.0))], {"footprint": R2_U_FOOTPRINT}, "PASS", "", (1, 1)),  # clip = 2 pieces
        ([_r2_row("on", _rect_nw(0.0, 2100.0, 100.0, 2200.0))], {"contract": {"world_anchor_km": [1.0, 0.0]}}, "PASS", "", (1, 1)),
        # Wholly outside the footprint, yet sitting in the lake: must not vanish (Alle HIGH), with or without receiver.
        ([_r2_row("far", _rect_nw(1300.0, 2300.0, 1310.0, 2310.0))], {}, "FAIL", "/far: water row has no area inside the zone footprint", (1, 0)),
        ([_r2_row("far", _rect_nw(1300.0, 2300.0, 1310.0, 2310.0), receiver=LAKE_RECEIVER)], {}, "FAIL", "/far: water row has no area inside the zone footprint", (1, 0)),
        ([_r2_row("off", _rect_nw(500.0, 2100.0, 600.0, 2200.0))], {"contract": {"world_anchor_km": [1.0, 0.0]}}, "FAIL", "/off: water row has no area inside the zone footprint", (1, 0)),
        # Boundary-only touches and sub-threshold area are not placement.
        ([_r2_row("edge", _rect_nw(1100.0, 2100.0, 1150.0, 2200.0))], {}, "FAIL", "/edge: water row has no area inside the zone footprint", (1, 0)),
        ([_r2_row("corner", _rect_nw(1100.0, 2200.0, 1150.0, 2250.0))], {}, "FAIL", "/corner: water row has no area inside the zone footprint", (1, 0)),
        ([_r2_row("notch", _rect_nw(970.0, 2100.0, 1030.0, 2190.0))], {"footprint": R2_U_FOOTPRINT}, "FAIL", "/notch: water row has no area inside the zone footprint", (1, 0)),
        ([_r2_row("micro", [[950.0, 2050.0], [950.00003, 2050.0], [950.0, 2050.00003]])], {}, "FAIL", "/micro: water row has no area inside the zone footprint", (1, 0)),
        # One good row must not launder a lost one (MM-L07 passes here, so MM-R08 is the only guard).
        ([_r2_row("ok", _rect_nw(1000.0, 2100.0, 1100.0, 2200.0)), _r2_row("far", _rect_nw(1300.0, 2300.0, 1310.0, 2310.0))], {}, "FAIL", "/far: water row has no area inside the zone footprint", (2, 1)),
        # Duplicate ids stay two ledger entries.
        ([_r2_row("dup", _rect_nw(1000.0, 2100.0, 1100.0, 2150.0)), _r2_row("dup", _rect_nw(1000.0, 2150.0, 1100.0, 2200.0))], {}, "PASS", "", (2, 2)),
        ([_r2_row("dup", _rect_nw(1000.0, 2100.0, 1100.0, 2200.0)), _r2_row("dup", _rect_nw(910.0, 2010.0, 920.0, 2020.0))], {}, "FAIL", "/dup#1: no receiver field and no wet contact", (2, 1)),
    ],
)  # fmt: skip
def test_mm_r08_every_declared_zone_water_row_is_accounted(
    rows: list[Any], kw: dict[str, Any], expected: str, needle: str, ledger: tuple[int, int]
) -> None:
    zid, cmap = _r2_zone(rows, **kw)
    r08 = cmap["MM-R08"]
    assert r08["status"] == expected, r08
    assert r08["details"]["zone_rows"][zid] == {"source": "override", "declared": ledger[0], "in_contact": ledger[1]}
    zone_contacts = [k for k in r08["details"]["contacts"] if k.startswith(f"{zid}/")]
    assert len(zone_contacts) == ledger[1], r08
    if needle:
        assert any(e.startswith(zid) and needle in e for e in r08["details"]["errors"]), r08
    # The invariant itself: PASS only when every declared row has a recorded contact.
    assert (expected == "PASS") == (ledger[0] == ledger[1])


def test_mm_r08_good_row_plus_lost_row_is_caught_by_r08_alone() -> None:
    zid, cmap = _r2_zone(
        [_r2_row("ok", _rect_nw(1000.0, 2100.0, 1100.0, 2200.0)), _r2_row("far", _rect_nw(1300.0, 2300.0, 1310.0, 2310.0))]
    )
    assert cmap["MM-L07"]["status"] == "PASS", cmap["MM-L07"]  # area parity cannot see the lost row
    assert cmap["MM-R08"]["status"] == "FAIL"
    assert cmap["MM-R08"]["details"]["contacts"][f"{zid}/ok"] == "lake:hearthbloom-great-lake"


@pytest.mark.parametrize(
    "plan, contract",
    [
        ({"roads": []}, None),  # no water list
        ({"water": ["not-a-row"]}, None),
        ({"water": [_r2_row("bow", [[950.0, 2050.0], [990.0, 2090.0], [990.0, 2050.0], [950.0, 2090.0]])]}, None),
        ({"water": [_r2_row("w", _rect_nw(0.0, 0.0, 5.0, 5.0))]}, {"world_anchor_km": "x"}),
    ],
)
def test_mm_r08_fails_on_its_own_when_a_plan_or_row_is_rejected_at_load(plan: dict[str, Any], contract: Any) -> None:
    doc, _ = make_valid_master_map()
    zid = _lake_corner_zone(doc, R2_FOOTPRINT)
    r08 = _validate(doc, zone_plan_overrides={zid: (plan, contract)})["MM-R08"]
    assert r08["status"] == "FAIL", r08
    assert any("kept declared water rows out of the contact check" in e for e in r08["details"]["errors"]), r08


@pytest.mark.parametrize(
    "tail, expected",
    [
        (((1600.0, 2450.0), (1600.0, 2400.0)), "FAIL"),  # Alle Note 1: island interior -> island shore
        (((1600.0, 2500.0), (1500.0, 2400.0)), "FAIL"),  # island interior -> island corner
        (((1500.0, 2450.0), (1500.0, 2550.0)), "FAIL"),  # glide along the island shore
        (((1500.0, 2100.0), (2500.0, 2100.0)), "FAIL"),  # glide along the outer shore, tip on dry land
        (((2300.0, 2000.0), (2500.0, 2200.0)), "FAIL"),  # dry-side tangent at the lake's NE corner
        (((1700.0, 2099.7),), "FAIL"),  # 0.3 m short (spec M3)
        (((1700.0, 2100.0),), "PASS"),  # snapped onto the outer shoreline (spec M3)
        (((1500.0, 2100.0), (1600.0, 2100.0)), "PASS"),  # along the outer shore, tip on the shore
        (((1450.0, 2500.0), (1500.0, 2500.0)), "PASS"),  # through water onto the island shore
        (((1600.0, 2500.0), (1450.0, 2500.0)), "PASS"),  # leaves the island into open water
        (((1450.0, 2500.0), (1750.0, 2500.0)), "PASS"),  # crosses the island, tip in water
        (((1450.0, 2500.0), (1600.0, 2500.0)), "PASS"),  # wet span before the tip enters the island
    ],
)
def test_mm_r08_lake_mouth_needs_open_water_or_outer_shore_tip(
    tail: tuple[tuple[float, float], ...], expected: str
) -> None:
    doc, _ = make_valid_master_map()
    _set_inflow_tail(doc, *tail)
    r08 = _validate(doc)["MM-R08"]
    mine = [e for e in r08["details"]["errors"] if e.startswith("river hearthbloom-basin-inflow:")]
    got = "PASS" if not mine and "river hearthbloom-basin-inflow" in r08["details"]["contacts"] else "FAIL"
    assert got == expected, r08


@pytest.mark.parametrize(
    "receiver, expected",
    [
        ({"kind": "frame_outflow"}, "FAIL"),  # Alle Note 2: an omitted ref is not ref null
        ({"kind": "lake"}, "FAIL"),
        ({"ref": None}, "FAIL"),
        ({}, "FAIL"),
        ({"kind": "frame_outflow", "ref": None}, "PASS"),
    ],
)
def test_mm_r08_receiver_needs_both_keys_explicit_even_when_the_row_meets_the_frame(
    receiver: dict[str, Any], expected: str
) -> None:
    zid, cmap = _edge_zone_r08({"polygon": _rect_nw(0.0, 1050.0, 50.0, 1100.0), "receiver": receiver})
    r08 = cmap["MM-R08"]
    assert r08["status"] == expected, r08
    if expected == "FAIL":
        assert any(e.startswith(f"{zid}/edge: malformed receiver") for e in r08["details"]["errors"]), r08
        assert f"{zid}/edge" not in r08["details"]["contacts"]
    else:
        assert r08["details"]["contacts"][f"{zid}/edge"] == "frame_outflow"


def _r2_corpus_case(case: str, forge: Path, tmp: Path) -> tuple[Path, Path | None, int, int]:
    """Rebuild Alle's three validate_master_map corpus cases from the frozen forge fixtures."""
    plan = json.loads((forge / D01_PLAN).read_text(encoding="utf-8"))
    contract: Path | None = forge / D01_CONTRACT
    expected_rc, declared = 1, 3
    if case == "maro-bell-anchor-omitted":
        contract = None  # plan-local coordinates read as master-frame
    elif case == "maro-bell-offset-water":
        for w in plan["water"]:
            key = "polygon" if "polygon" in w else "poly"
            w[key] = [[p[0] + 500.0, *p[1:]] for p in w[key]]
    else:  # maro-bell-dry-control
        plan["water"] = []
        expected_rc, declared = 0, 0
    out = tmp / f"{case}.plan.json"
    out.write_text(json.dumps(plan), encoding="utf-8")
    return out, contract, expected_rc, declared


@pytest.mark.parametrize("case", ["maro-bell-anchor-omitted", "maro-bell-offset-water", "maro-bell-dry-control"])
def test_alle_583_corpus_cases_exit_code_and_row_ledger(
    case: str, frozen_map_forge: Path, frozen_master: Path, tmp_path: Path
) -> None:
    plan, contract, expected_rc, declared = _r2_corpus_case(case, frozen_map_forge, tmp_path)
    override = f"town-lantern-hollow={plan}" + (f":{contract}" if contract else "")
    out = tmp_path / "r.json"
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), "--master-map", str(frozen_master), "--stage", "draft",
         "--json-out", str(out), "--zone-plan-override", override],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    rules = _check_map(json.loads(out.read_text(encoding="utf-8")))
    r08 = rules["MM-R08"]
    assert proc.returncode == expected_rc, proc.stdout[-400:]
    assert r08["details"]["zone_rows"]["town-lantern-hollow"] == {"source": "override", "declared": declared, "in_contact": 0}
    failing = {k for k, v in rules.items() if v["status"] == "FAIL"}
    if expected_rc == 0:
        assert failing == set() and r08["status"] == "PASS"
        return
    assert failing == {"MM-R08"}  # expected_rule in Alle's case.json
    lost = sorted(e.split(":")[0] for e in r08["details"]["errors"] if "no area inside the zone footprint" in e)
    assert lost == [
        "town-lantern-hollow/river_east_reach",
        "town-lantern-hollow/river_south_bend",
        "town-lantern-hollow/river_west_reach",
    ]


@pytest.mark.parametrize(
    "mutate, needle",
    [
        (lambda rv: rv.__setitem__("mouth", {"kind": "frame_outflow", "ref": "x"}), "frame_outflow mouth must have ref null"),
        (lambda rv: rv.__setitem__("mouth", {"kind": "frame_outflow"}), "explicit mouth {kind, ref}"),
        (lambda rv: rv.__setitem__("mouth", {"kind": "frame_outflow", "ref": None, "via": "x"}), "explicit mouth {kind, ref}"),
        (lambda rv: rv.pop("mouth"), "explicit mouth {kind, ref}"),
        (lambda rv: rv.__setitem__("centreline", rv["centreline"][:1]), "2+ point centreline"),
        (lambda rv: rv.__setitem__("mouth", {"kind": "lake", "ref": ["hearthbloom-great-lake"]}), "not found in master map"),
    ],
)  # fmt: skip
def test_mm_r08_master_river_is_never_skipped(mutate: Any, needle: str) -> None:
    doc, _ = make_valid_master_map()
    mutate(doc["rivers"][1])  # glaze-river, frame_outflow in the valid map
    r08 = _validate(doc)["MM-R08"]
    assert r08["status"] == "FAIL", r08
    assert any(e.startswith("river glaze-river: ") and needle in e for e in r08["details"]["errors"]), r08
    assert "river glaze-river" not in r08["details"]["contacts"]


# ---------------------------------------------------------------------------
# F-432 (#617): region ops must be translation-invariant (MM-L07 at world coords)
# ---------------------------------------------------------------------------

WEST_REACH_SHIFT = (3120.0, 2480.0)
# Live F-030 West Reach river centreline (x, y, surface_y, width), world metres.
WEST_REACH_CL = [
    [3043.0, 2432.0, 24.84, 18.0], [3042.3, 2436.95, 24.8384, 17.78], [3041.73, 2441.91, 24.8367, 17.86],
    [3041.29, 2446.89, 24.8351, 18.04], [3040.96, 2451.88, 24.8335, 18.14], [3040.79, 2456.88, 24.8318, 18.1],
    [3040.76, 2461.87, 24.8302, 17.92], [3040.83, 2466.86, 24.8286, 17.75], [3040.96, 2471.86, 24.8269, 17.64],
    [3041.09, 2476.85, 24.8253, 17.65], [3041.16, 2481.85, 24.8237, 17.85], [3041.18, 2486.85, 24.822, 18.32],
    [3041.24, 2491.85, 24.8204, 18.97], [3041.46, 2496.84, 24.8188, 19.65], [3041.98, 2501.81, 24.8171, 20.18],
    [3042.8, 2506.74, 24.8155, 20.5], [3043.84, 2511.63, 24.8139, 20.67], [3045.16, 2516.44, 24.8122, 20.81],
    [3046.81, 2521.16, 24.8106, 20.97], [3048.88, 2525.7, 24.809, 21.16], [3051.38, 2530.02, 24.8073, 21.43],
    [3055.17, 2532.81, 24.8058, 18.63], [3059.42, 2535.02, 24.8042, 16.44], [3064.25, 2536.29, 24.8026, 16.5],
    [3071.99, 2538.32, 24.8, 16.5],
]
# Union area of the corridor's segment quads + joint fills, from shapely unary_union (independent of vmm).
WEST_REACH_AREA_M2 = 2290.3112


def _shift_cl(cl: list[list[float]], dx: float, dy: float) -> list[list[float]]:
    return [[p[0] + dx, p[1] + dy, *p[2:]] for p in cl]


def _is_convex_ccw(piece: list[tuple[float, float]]) -> bool:
    n = len(piece)
    return all(vmm._cross(piece[i], piece[(i + 1) % n], piece[(i + 2) % n]) >= -1e-6 for i in range(n))


def test_clip_halfplane_keeps_intersections_on_the_segment() -> None:
    """Two same-side vertices split by the -1e-11 band must not emit a vertex off their edge."""
    poly = [(0.0, -3e-11), (100.0, -0.5e-11), (100.0, 10.0), (0.0, 10.0)]
    out = vmm._clip_convex_by_halfplane(poly, (0.0, 0.0), (1.0, 0.0))
    assert all(0.0 <= x <= 100.0 for x, _ in out), out
    assert vmm.signed_area(out) == pytest.approx(1000.0, abs=1e-6)


def test_river_wet_region_area_is_translation_invariant() -> None:
    local = _shift_cl(WEST_REACH_CL, -WEST_REACH_SHIFT[0], -WEST_REACH_SHIFT[1])
    local_wet, world_wet = vmm.river_wet_region(local), vmm.river_wet_region(WEST_REACH_CL)
    assert vmm.region_area(world_wet) == pytest.approx(vmm.region_area(local_wet), abs=1e-4)
    assert vmm.region_area(world_wet) == pytest.approx(WEST_REACH_AREA_M2, abs=1e-3)
    assert all(_is_convex_ccw(p) for p in world_wet + local_wet)


def _l07_metrics(cl: list[list[float]], foot: list[vmm.Point2], zone_rows: list[list[vmm.Point2]]) -> tuple[float, float]:
    """MM-L07's region pipeline: master river wet ∩ footprint vs zone water rows ∩ footprint."""
    foot_parts = vmm.region_of(foot)
    master_wet = vmm.region_union([vmm.region_meet(vmm.river_wet_region(cl), foot_parts)])
    zone_wet = vmm.region_meet(vmm.region_union([vmm.region_of(r) for r in zone_rows]), foot_parts)
    return (
        vmm.region_area(vmm.region_minus(zone_wet, master_wet)),
        vmm.region_area(vmm.region_minus(master_wet, zone_wet)),
    )


def test_mm_l07_region_metrics_are_translation_invariant() -> None:
    dx, dy = WEST_REACH_SHIFT
    local = _shift_cl(WEST_REACH_CL, -dx, -dy)
    foot = [(-90.0, -40.0), (-40.0, -40.0), (-40.0, 60.0), (-90.0, 60.0)]
    rows = [[(-88.0, -40.0), (-70.0, -40.0), (-70.0, 60.0), (-88.0, 60.0)]]

    def move(ring: list[vmm.Point2]) -> list[vmm.Point2]:
        return [(x + dx, y + dy) for x, y in ring]

    at_origin = _l07_metrics(local, foot, rows)
    at_world = _l07_metrics(_shift_cl(local, dx, dy), move(foot), [move(r) for r in rows])
    for o, w in zip(at_origin, at_world):
        assert w == pytest.approx(o, abs=1e-4)
        assert (w > 1.0) == (o > 1.0)
