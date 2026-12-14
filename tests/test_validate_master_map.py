from __future__ import annotations

import copy
import hashlib
import json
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

